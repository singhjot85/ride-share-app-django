package com.partload.driver.ui.auth

import com.partload.driver.domain.AuthError

fun AuthError.message(): String = when (this) {
    AuthError.InvalidOtp -> "Wrong OTP. Please try again."
    AuthError.Expired -> "This OTP has expired. Request a new one."
    AuthError.TooManyAttempts -> "Too many wrong attempts. Request a new OTP."
    AuthError.RateLimited -> "Too many requests. Please wait a while and try again."
    AuthError.Network -> "Network problem. Check your connection and try again."
    AuthError.AlreadyRegistered -> "This number is already registered. Please log in instead."
    AuthError.InvalidPhone -> "This number or email isn't valid. Please check it and try again."
    AuthError.Locked -> "Too many failed attempts. Please try again after some time."
    AuthError.Disabled -> "OTP login is not available right now. Please try again later."
    AuthError.UsernameTaken -> "This username is already taken. Please choose another."
    AuthError.Server -> "Server problem. The sign-in service is not responding correctly. Please try again later."
    AuthError.InvalidDetails -> "Some of your details were not accepted. Please check them and try again."
}
