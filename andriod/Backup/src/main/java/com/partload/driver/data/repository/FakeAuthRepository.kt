package com.partload.driver.data.repository

import com.partload.driver.domain.AuthError
import com.partload.driver.domain.AuthException
import com.partload.driver.domain.AuthIdentity
import com.partload.driver.domain.AuthRepository
import com.partload.driver.domain.RegistrationRequest
import com.partload.driver.domain.VerifyResult
import kotlinx.coroutines.delay
import javax.inject.Inject

/**
 * Stand-in until the Django backend exists.
 * OTP 123456 = success, 111111 = expired, 222222 = too many attempts, anything else = wrong OTP.
 * Phone 9999999999 is treated as "already registered" during registration.
 */
class FakeAuthRepository @Inject constructor() : AuthRepository {

    override suspend fun requestOtp(identity: AuthIdentity): Result<Unit> {
        delay(600)
        return Result.success(Unit)
    }

    override suspend fun verifyOtp(identity: AuthIdentity, otp: String): Result<VerifyResult> {
        delay(600)
        return otpOutcome(otp)?.let { Result.failure(it) }
            ?: Result.success(VerifyResult(isNewUser = false))
    }

    override suspend fun requestRegistrationOtp(identity: AuthIdentity): Result<Unit> {
        delay(600)
        return if (identity.value == "9999999999") {
            Result.failure(AuthException(AuthError.AlreadyRegistered))
        } else {
            Result.success(Unit)
        }
    }

    override suspend fun register(request: RegistrationRequest): Result<Unit> {
        delay(600)
        return otpOutcome(request.otp)?.let { Result.failure(it) } ?: Result.success(Unit)
    }

    /** null = OTP accepted, otherwise the error to return. */
    private fun otpOutcome(otp: String): AuthException? = when (otp) {
        "123456" -> null
        "111111" -> AuthException(AuthError.Expired)
        "222222" -> AuthException(AuthError.TooManyAttempts)
        else -> AuthException(AuthError.InvalidOtp)
    }
}
