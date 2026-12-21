package com.partload.driver.util

/** Indian mobile number: 10 digits starting with 6-9. */
fun isValidIndianMobile(phone: String): Boolean =
    phone.length == 10 && phone.all { it.isDigit() } && phone[0] in '6'..'9'

private val EMAIL_REGEX = Regex("^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,}$")

fun isValidEmail(email: String): Boolean = EMAIL_REGEX.matches(email.trim())

private val USERNAME_REGEX = Regex("^[A-Za-z0-9._]{3,30}$")

/** Username for sign-up: 3-30 letters, digits, dots or underscores. */
fun isValidUsername(username: String): Boolean = USERNAME_REGEX.matches(username)
