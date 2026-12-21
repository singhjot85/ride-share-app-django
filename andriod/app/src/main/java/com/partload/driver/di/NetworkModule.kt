package com.partload.driver.di

import android.util.Log
import com.partload.driver.BuildConfig
import com.partload.driver.data.remote.AuthApi
import com.partload.driver.data.remote.AuthPaths
import com.partload.driver.data.remote.AuthTokensResponse
import com.partload.driver.data.remote.CustomerApi
import com.partload.driver.data.remote.DocumentApi
import com.partload.driver.data.remote.TokenRefreshRequest
import com.partload.driver.data.remote.TransitApi
import com.partload.driver.data.local.TokenStore
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent
import kotlinx.serialization.json.Json
import okhttp3.Authenticator
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import okhttp3.Route
import okhttp3.logging.HttpLoggingInterceptor
import retrofit2.Retrofit
import retrofit2.converter.kotlinx.serialization.asConverterFactory
import java.util.concurrent.TimeUnit
import javax.inject.Singleton

@Module
@InstallIn(SingletonComponent::class)
object NetworkModule {

    /** Host header the local Django backend expects (django-tenants subdomain). */
    private const val DEV_TENANT_HOST = "rideshare.localhost"
    private val IP_V4 = Regex("^\\d{1,3}(\\.\\d{1,3}){3}$")

    @Provides
    @Singleton
    fun provideJson(): Json = Json {
        ignoreUnknownKeys = true
        explicitNulls = false
    }

    @Provides
    @Singleton
    fun provideOkHttp(tokenStore: TokenStore, json: Json): OkHttpClient {
        val builder = OkHttpClient.Builder()
            .addInterceptor { chain ->
                // Public endpoints (send/login/signup OTP, social, refresh, logout,
                // unlock) must NOT carry a (possibly expired) Bearer token: SimpleJWT
                // would reject the request before the view runs. Everything else —
                // including GET /auth/user/ — gets the JWT.
                val request = chain.request()
                val token = tokenStore.accessToken
                val path = request.url.encodedPath
                val isPublic = path.startsWith("/api/users/v1/auth/otp/") ||
                    path.startsWith("/api/users/v1/auth/social/") ||
                    path == AuthPaths.TOKEN_REFRESH ||
                    path == "/api/users/v1/auth/logout/" ||
                    path == "/api/users/v1/auth/unlock/"
                chain.proceed(
                    if (token.isNullOrBlank() || isPublic) request
                    else request.newBuilder().header("Authorization", "Bearer $token").build()
                )
            }
            // Access tokens live ~45 min (60 min lifetime with jitter); silently
            // exchange the refresh token on a 401 instead of failing the call.
            .authenticator(TokenAuthenticator(tokenStore, json))
            .addInterceptor { chain ->
                // Local dev: the backend picks its tenant from the Host header
                // (rideshare.localhost), but the phone reaches the PC by IP address.
                // Keep connecting to the IP and only change the Host header.
                val request = chain.request()
                if (BuildConfig.DEBUG && IP_V4.matches(request.url.host)) {
                    chain.proceed(request.newBuilder().header("Host", DEV_TENANT_HOST).build())
                } else {
                    chain.proceed(request)
                }
            }
            .connectTimeout(20, TimeUnit.SECONDS)
            .readTimeout(20, TimeUnit.SECONDS)
            .writeTimeout(60, TimeUnit.SECONDS) // PDF uploads can be up to 10 MB
        if (BuildConfig.DEBUG) {
            builder.addInterceptor(
                HttpLoggingInterceptor().apply { level = HttpLoggingInterceptor.Level.BODY }
            )
        }
        return builder.build()
    }

    @Provides
    @Singleton
    fun provideRetrofit(client: OkHttpClient, json: Json): Retrofit =
        Retrofit.Builder()
            .baseUrl(BuildConfig.API_BASE_URL)
            .client(client)
            .addConverterFactory(json.asConverterFactory("application/json".toMediaType()))
            .build()

    @Provides
    @Singleton
    fun provideAuthApi(retrofit: Retrofit): AuthApi = retrofit.create(AuthApi::class.java)

    @Provides
    @Singleton
    fun provideDocumentApi(retrofit: Retrofit): DocumentApi = retrofit.create(DocumentApi::class.java)

    @Provides
    @Singleton
    fun provideCustomerApi(retrofit: Retrofit): CustomerApi = retrofit.create(CustomerApi::class.java)

    @Provides
    @Singleton
    fun provideTransitApi(retrofit: Retrofit): TransitApi = retrofit.create(TransitApi::class.java)
}

/**
 * On a 401, exchanges the stored refresh token at
 * `POST /api/users/v1/auth/token/refresh/` and retries the original request
 * once with the new access token. The backend rotates refresh tokens and
 * blacklists the old one, so concurrent 401s are serialized: threads that
 * find the token already replaced simply retry with the current one.
 * The refresh call uses a bare client (no interceptors/authenticator) so it
 * can never recurse, and it keeps the original scheme/host/port — including
 * the tenant Host header the app interceptor added to the failed request.
 */
private class TokenAuthenticator(
    private val tokenStore: TokenStore,
    private val json: Json,
) : Authenticator {

    private val refreshClient = OkHttpClient.Builder()
        .connectTimeout(20, TimeUnit.SECONDS)
        .readTimeout(20, TimeUnit.SECONDS)
        .build()

    override fun authenticate(route: Route?, response: Response): Request? {
        if (responseCount(response) >= 2) return null

        val failedRequest = response.request
        val path = failedRequest.url.encodedPath
        val failedToken = failedRequest.header("Authorization")
            ?.removePrefix("Bearer ")?.takeIf { it.isNotBlank() }
        // Public calls carry no Bearer token; a 401 there is a real auth
        // failure (wrong OTP, ...), not an expired session.
        if (failedToken == null || path == AuthPaths.TOKEN_REFRESH) return null

        return synchronized(this) {
            val currentToken = tokenStore.accessToken
            if (!currentToken.isNullOrBlank() && currentToken != failedToken) {
                // Another thread already refreshed while we waited for the lock.
                return@synchronized withBearer(failedRequest, currentToken)
            }

            val refresh = tokenStore.refreshToken?.takeIf { it.isNotBlank() }
                ?: return@synchronized null

            val refreshUrl = failedRequest.url.newBuilder()
                .encodedPath(AuthPaths.TOKEN_REFRESH)
                .encodedQuery(null)
                .encodedFragment(null)
                .build()
            val body = json.encodeToString(
                TokenRefreshRequest.serializer(), TokenRefreshRequest(refresh),
            ).toRequestBody("application/json".toMediaType())
            val refreshRequest = Request.Builder()
                .url(refreshUrl)
                .post(body)
                // Keep the tenant routing of the failed request (debug IP dev setup).
                .apply {
                    failedRequest.header("Host")?.let { header("Host", it) }
                }
                .build()

            try {
                refreshClient.newCall(refreshRequest).execute().use { refreshResponse ->
                    if (!refreshResponse.isSuccessful) {
                        Log.e(TAG, "token refresh failed: HTTP ${refreshResponse.code}")
                        if (refreshResponse.code == 401) tokenStore.clear()
                        return@synchronized null
                    }
                    val tokens = json.decodeFromString(
                        AuthTokensResponse.serializer(),
                        refreshResponse.body?.string().orEmpty(),
                    )
                    val newAccess = tokens.access?.takeIf { it.isNotBlank() }
                        ?: return@synchronized null
                    tokenStore.accessToken = newAccess
                    tokens.refresh?.let { tokenStore.refreshToken = it }
                    withBearer(failedRequest, newAccess)
                }
            } catch (e: Exception) {
                Log.e(TAG, "token refresh failed", e)
                null
            }
        }
    }

    private fun withBearer(request: Request, accessToken: String): Request =
        request.newBuilder().header("Authorization", "Bearer $accessToken").build()

    /** How many responses came before this one (401 retries of the same call). */
    private fun responseCount(response: Response): Int {
        var count = 1
        var prior = response.priorResponse
        while (prior != null) {
            count++
            prior = prior.priorResponse
        }
        return count
    }

    private companion object {
        const val TAG = "TokenAuthenticator"
    }
}
