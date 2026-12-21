package com.partload.driver.data.repository

import com.partload.driver.data.local.TokenStore
import com.partload.driver.data.remote.AuthApi
import com.partload.driver.data.remote.AuthTokensResponse
import com.partload.driver.data.remote.EmailOtpLoginRequest
import com.partload.driver.data.remote.EmailOtpSendRequest
import com.partload.driver.data.remote.EmailOtpSignupRequest
import com.partload.driver.data.remote.OtpPurpose
import com.partload.driver.data.remote.SmsOtpLoginRequest
import com.partload.driver.data.remote.SmsOtpSendRequest
import com.partload.driver.data.remote.SmsOtpSignupRequest
import com.partload.driver.domain.AuthChannel
import com.partload.driver.domain.AuthError
import com.partload.driver.domain.AuthException
import com.partload.driver.domain.AuthIdentity
import com.partload.driver.domain.AuthRepository
import com.partload.driver.domain.RegistrationRequest
import com.partload.driver.domain.VerifyResult
import android.util.Log
import kotlinx.coroutines.CancellationException
import com.partload.driver.data.remote.extractCustomerId
import kotlinx.serialization.json.Json
import okhttp3.ResponseBody
import retrofit2.Response
import javax.inject.Inject

/**
 * Real auth against the users service (/api/users/v1/auth/otp/{email|sms}/...).
 *
 *   send   (purpose = login | signup) -> 202
 *   login  (identifier + otp_code)    -> 200 { access, refresh, user, ... }
 *   signup (name, username, identifier + otp_code) -> 2xx { access, refresh, user, ... }
 *
 * The JWT pair is returned in the response body and kept in [TokenStore]; the
 * AuthInterceptor then sends it as "Authorization: Bearer ...".
 */
class RemoteAuthRepository @Inject constructor(
    private val api: AuthApi,
    private val tokenStore: TokenStore,
    private val json: Json,
) : AuthRepository {

    // ---- Login ----

    override suspend fun requestOtp(identity: AuthIdentity): Result<Unit> =
        sendOtp(identity, OtpPurpose.LOGIN)

    override suspend fun verifyOtp(identity: AuthIdentity, otp: String): Result<VerifyResult> =
        safeCall {
            val response = when (identity.channel) {
                AuthChannel.Phone -> api.smsLogin(SmsOtpLoginRequest(phoneNumber(identity.value), otp))
                AuthChannel.Email -> api.emailLogin(EmailOtpLoginRequest(identity.value, otp))
            }
            if (response.isSuccessful) {
                saveSession(response)
                Result.success(VerifyResult(isNewUser = false))
            } else {
                failure(response.toVerifyError(signup = false))
            }
        }

    // ---- Sign-up ----

    override suspend fun requestRegistrationOtp(identity: AuthIdentity): Result<Unit> =
        sendOtp(identity, OtpPurpose.SIGNUP)

    override suspend fun register(request: RegistrationRequest): Result<Unit> = safeCall {
        val response = when (request.channel) {
            AuthChannel.Phone -> api.smsSignup(
                SmsOtpSignupRequest(
                    firstName = request.firstName,
                    lastName = request.lastName,
                    username = request.username,
                    phoneNumber = phoneNumber(request.phone),
                    otpCode = request.otp,
                )
            )
            AuthChannel.Email -> api.emailSignup(
                EmailOtpSignupRequest(
                    firstName = request.firstName,
                    lastName = request.lastName,
                    username = request.username,
                    email = request.email.orEmpty(),
                    otpCode = request.otp,
                )
            )
        }
        if (response.isSuccessful) {
            saveSession(response)
            Result.success(Unit)
        } else {
            failure(response.toVerifyError(signup = true))
        }
    }

    // ---- Internals ----

    private suspend fun sendOtp(identity: AuthIdentity, purpose: String): Result<Unit> = safeCall {
        val response = when (identity.channel) {
            AuthChannel.Phone -> api.sendSmsOtp(SmsOtpSendRequest(phoneNumber(identity.value), purpose))
            AuthChannel.Email -> api.sendEmailOtp(EmailOtpSendRequest(identity.value, purpose))
        }
        if (response.isSuccessful) Result.success(Unit) else failure(response.toSendError())
    }

    /** E.164 format, as in the Postman collection ("+918360190634"). */
    private fun phoneNumber(digits: String) = "+91$digits"

    /** Reads access/refresh from the body and stores them. A body we cannot read is ignored. */
    private fun saveSession(response: Response<ResponseBody>) {
        val text = try { response.body()?.string().orEmpty() } catch (e: Exception) { "" }
        val tokens = try {
            json.decodeFromString(AuthTokensResponse.serializer(), text)
        } catch (e: Exception) {
            null
        } ?: return
        tokens.access?.let { tokenStore.accessToken = it }
        tokens.refresh?.let { tokenStore.refreshToken = it }
        // The login/signup reply nests the CRM customer under `user.customer.id`.
        // If it is missing here, RemoteDocumentRepository re-fetches it from
        // GET /auth/user/ before uploading documents.
        extractCustomerId(json, text)?.let { tokenStore.customerId = it }
    }

    private fun Response<*>.toSendError(): AuthError = when (code()) {
        400 -> AuthError.InvalidPhone
        403 -> AuthError.Disabled
        423 -> AuthError.Locked
        429 -> AuthError.RateLimited
        else -> { Log.e(TAG, "send OTP failed: HTTP ${code()}"); AuthError.Server }
    }

    private fun Response<*>.toVerifyError(signup: Boolean): AuthError {
        val text = errorText()
        return when (code()) {
            400, 409, 422 -> when {
                text.contains("expire") -> AuthError.Expired
                // Phone/email already registered wins over "username taken": the user should log in.
                signup && (text.contains("phone_number") || text.contains("email")) &&
                        text.contains("exist") -> AuthError.AlreadyRegistered
                signup && text.contains("username") && text.contains("exist") -> AuthError.UsernameTaken
                signup && text.contains("already") -> AuthError.AlreadyRegistered
                signup && (text.contains("first_name") || text.contains("last_name") ||
                        text.contains("email") || text.contains("phone_number")) &&
                        !text.contains("otp") -> AuthError.InvalidDetails
                else -> AuthError.InvalidOtp
            }
            403 -> AuthError.Disabled
            423 -> AuthError.Locked
            429 -> AuthError.RateLimited
            else -> { Log.e(TAG, "verify failed: HTTP ${code()}"); AuthError.Server }
        }
    }

    private fun Response<*>.errorText(): String =
        try { errorBody()?.string().orEmpty().lowercase() } catch (e: Exception) { "" }

    private fun <T> failure(error: AuthError): Result<T> = Result.failure(AuthException(error))

    private suspend fun <T> safeCall(block: suspend () -> Result<T>): Result<T> = try {
        block()
    } catch (e: CancellationException) {
        throw e
    } catch (e: Exception) {
        Log.e(TAG, "auth call failed", e) // real cause: DNS, timeout, cleartext blocked, bad JSON...
        failure(AuthError.Network)
    }

    private companion object {
        const val TAG = "RemoteAuth"
    }
}
