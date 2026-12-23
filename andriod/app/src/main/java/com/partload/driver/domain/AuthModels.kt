package com.partload.driver.domain

enum class AuthError {
    InvalidOtp, Expired, TooManyAttempts, RateLimited, Network, AlreadyRegistered,
    InvalidPhone,   // 400 on send: backend rejected the number / email
    Locked,         // 423: too many failed attempts, temporarily locked
    Disabled,       // 403: OTP login switched off on the server
    UsernameTaken,  // signup: the chosen username already exists
    InvalidDetails, // signup: backend rejected name / username / email
    Server,         // 404 / 5xx: the server answered but the auth service is missing or failing
}

class AuthException(val error: AuthError) : Exception(error.name)

fun Throwable.toAuthError(): AuthError = (this as? AuthException)?.error ?: AuthError.Network

/** Which OTP channel the backend should use. */
enum class AuthChannel { Phone, Email }

/**
 * Who is signing in. For [AuthChannel.Phone] [value] is the 10-digit Indian number (no +91),
 * for [AuthChannel.Email] it is the email address.
 */
data class AuthIdentity(val channel: AuthChannel, val value: String) {
    companion object {
        fun phone(number: String) = AuthIdentity(AuthChannel.Phone, number)
        fun email(address: String) = AuthIdentity(AuthChannel.Email, address.trim())
    }
}

/** [isNewUser] is true only after a sign-up; a login is always an existing user. */
data class VerifyResult(val isNewUser: Boolean)

data class RegistrationRequest(
    val firstName: String,
    val lastName: String,
    val username: String,
    val email: String?,   // optional contact email; only sent when [channel] is Email
    val phone: String,
    val otp: String,
    val photoUri: String? = null,
    val channel: AuthChannel = AuthChannel.Phone,
)

interface AuthRepository {
    /** Sends a login OTP. */
    suspend fun requestOtp(identity: AuthIdentity): Result<Unit>
    /** Logs in with the OTP; tokens are stored on success. */
    suspend fun verifyOtp(identity: AuthIdentity, otp: String): Result<VerifyResult>

    /** Sends a sign-up OTP. */
    suspend fun requestRegistrationOtp(identity: AuthIdentity): Result<Unit>
    /** Creates the account with the OTP; tokens are stored on success. */
    suspend fun register(request: RegistrationRequest): Result<Unit>
}
