package com.partload.driver.data.remote

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import okhttp3.ResponseBody
import retrofit2.Response
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.POST

/**
 * The users service lives under /api/users/v1/, not /api/v1/ like the rest of the API.
 * A leading "/" in a Retrofit path replaces the base URL's path, so these resolve to
 * http(s)://<host>/api/users/v1/... in both debug and release.
 */
object AuthPaths {
    const val EMAIL_SEND = "/api/users/v1/auth/otp/email/send/"
    const val EMAIL_LOGIN = "/api/users/v1/auth/otp/email/login/"
    const val EMAIL_SIGNUP = "/api/users/v1/auth/otp/email/signup/"

    const val SMS_SEND = "/api/users/v1/auth/otp/sms/send/"
    const val SMS_LOGIN = "/api/users/v1/auth/otp/sms/login/"
    const val SMS_SIGNUP = "/api/users/v1/auth/otp/sms/signup/"

    /** Authenticated: the logged-in user, including the linked CRM `customer` (with its id). */
    const val USER = "/api/users/v1/auth/user/"
    const val TOKEN_REFRESH = "/api/users/v1/auth/token/refresh/"
}

/** purpose values accepted by the send endpoints. */
object OtpPurpose {
    const val LOGIN = "login"
    const val SIGNUP = "signup"
}

// ---- Request bodies (field names match the Postman collection exactly) ----

@Serializable
data class EmailOtpSendRequest(
    val email: String,
    val purpose: String,
)

@Serializable
data class EmailOtpLoginRequest(
    val email: String,
    @SerialName("otp_code") val otpCode: String,
)

@Serializable
data class EmailOtpSignupRequest(
    @SerialName("first_name") val firstName: String,
    @SerialName("last_name") val lastName: String,
    val username: String,
    val email: String,
    @SerialName("otp_code") val otpCode: String,
)

@Serializable
data class SmsOtpSendRequest(
    @SerialName("phone_number") val phoneNumber: String,
    val purpose: String,
)

@Serializable
data class SmsOtpLoginRequest(
    @SerialName("phone_number") val phoneNumber: String,
    @SerialName("otp_code") val otpCode: String,
)

@Serializable
data class SmsOtpSignupRequest(
    @SerialName("first_name") val firstName: String,
    @SerialName("last_name") val lastName: String,
    val username: String,
    @SerialName("phone_number") val phoneNumber: String,
    @SerialName("otp_code") val otpCode: String,
)

/** SimpleJWT refresh: POST {"refresh": ...} -> {"access": ..., "refresh": ...} (rotated). */
@Serializable
data class TokenRefreshRequest(val refresh: String)

// ---- Response bodies (login / signup success) ----

@Serializable
data class AuthTokensResponse(
    val access: String? = null,
    val refresh: String? = null,
    @SerialName("access_expires_in") val accessExpiresIn: Long? = null,
    val user: AuthUserDto? = null,
    @SerialName("redirect_url") val redirectUrl: String? = null,
)

@Serializable
data class AuthUserDto(
    val id: String? = null,
    val username: String? = null,
    val email: String? = null,
    @SerialName("phone_number") val phoneNumber: String? = null,
    @SerialName("first_name") val firstName: String? = null,
    @SerialName("last_name") val lastName: String? = null,
    @SerialName("full_name") val fullName: String? = null,
    @SerialName("is_phone_verified") val isPhoneVerified: Boolean? = null,
    @SerialName("is_email_verified") val isEmailVerified: Boolean? = null,
)

/**
 * Send returns 202 with {"detail": "..."}; login/signup return the JWT pair in the body.
 * We take the raw [ResponseBody] and parse it ourselves so an unexpected body shape can
 * never turn a successful call into a failure.
 */
interface AuthApi {
    @POST(AuthPaths.EMAIL_SEND)
    suspend fun sendEmailOtp(@Body body: EmailOtpSendRequest): Response<ResponseBody>

    @POST(AuthPaths.EMAIL_LOGIN)
    suspend fun emailLogin(@Body body: EmailOtpLoginRequest): Response<ResponseBody>

    @POST(AuthPaths.EMAIL_SIGNUP)
    suspend fun emailSignup(@Body body: EmailOtpSignupRequest): Response<ResponseBody>

    @POST(AuthPaths.SMS_SEND)
    suspend fun sendSmsOtp(@Body body: SmsOtpSendRequest): Response<ResponseBody>

    @POST(AuthPaths.SMS_LOGIN)
    suspend fun smsLogin(@Body body: SmsOtpLoginRequest): Response<ResponseBody>

    @POST(AuthPaths.SMS_SIGNUP)
    suspend fun smsSignup(@Body body: SmsOtpSignupRequest): Response<ResponseBody>

    /**
     * The current user incl. `customer: {id, full_name, customer_type, status}`.
     * Used to recover the CRM customer id when it was not captured at login
     * (e.g. a session saved before customer-id extraction existed).
     * Needs the Bearer token; the interceptor must not treat this as public.
     */
    @GET(AuthPaths.USER)
    suspend fun userDetails(): Response<ResponseBody>

    /** Exchanges the refresh token for a new pair. Handled by the OkHttp authenticator. */
    @POST(AuthPaths.TOKEN_REFRESH)
    suspend fun refreshToken(@Body body: TokenRefreshRequest): Response<AuthTokensResponse>
}
