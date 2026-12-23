package com.partload.driver.util

import com.partload.driver.ui.i18n.Strings
import java.text.NumberFormat
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.format.DateTimeFormatter
import java.time.temporal.ChronoUnit
import java.util.Locale

private val IndiaLocale = Locale("en", "IN")

/** 16800 -> "₹16,800" (Indian digit grouping). */
fun formatRupees(amount: Int): String =
    "₹" + NumberFormat.getIntegerInstance(IndiaLocale).format(amount)

private val DayMonth = DateTimeFormatter.ofPattern("d MMM", Locale.ENGLISH)
private val DayMonthYear = DateTimeFormatter.ofPattern("d MMM yyyy", Locale.ENGLISH)

fun shortDate(date: LocalDate): String = date.format(DayMonth)
fun fullDate(date: LocalDate): String = date.format(DayMonthYear)

private val RideDateTime = DateTimeFormatter.ofPattern("EEE, d MMM · h:mm a", Locale.ENGLISH)

/** 2026-12-18T06:30 -> "Fri, 18 Dec · 6:30 AM" */
fun rideDateTime(dateTime: LocalDateTime): String = dateTime.format(RideDateTime)

/** 12000.0 -> "12,000" (Indian digit grouping, no decimals when whole). */
fun formatKg(kg: Double): String =
    NumberFormat.getIntegerInstance(IndiaLocale).format(kg.toLong())

/** "Today", "Tomorrow", otherwise "12 Nov". */
fun friendlyDate(date: LocalDate, t: Strings): String = when (ChronoUnit.DAYS.between(LocalDate.now(), date)) {
    0L -> t.today
    1L -> t.tomorrow
    else -> shortDate(date)
}

enum class ExpiryState { EXPIRED, SOON, VALID }

/** Expired = date passed, Soon = within 30 days. */
fun expiryState(date: LocalDate, today: LocalDate = LocalDate.now()): ExpiryState {
    val days = ChronoUnit.DAYS.between(today, date)
    return when {
        days < 0 -> ExpiryState.EXPIRED
        days <= 30 -> ExpiryState.SOON
        else -> ExpiryState.VALID
    }
}
