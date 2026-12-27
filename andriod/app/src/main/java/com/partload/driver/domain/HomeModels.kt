package com.partload.driver.domain

import java.time.LocalDate
import java.time.LocalDateTime

/** Where an order is in its life. Drives which Orders tab it shows in. */
enum class OrderStage(val step: Int) {
    UPCOMING(0),        // accepted, driver has not left yet
    GOING_TO_PICKUP(1), // driving to the source
    LOADING(2),         // at pickup, cargo being loaded
    ON_THE_WAY(3),      // driving to the destination
    DELIVERED(4),       // done -> "Past"
    REQUESTED(5),       // shipper created it, driver has not responded yet
    REJECTED(6),        // driver rejected (or cancelled/expired/bounced)
}

data class Order(
    val id: String,
    val source: Place,
    val destination: Place,
    val cargo: String,
    val weightKg: Int,
    val distanceKm: Int,
    val fareRupees: Int,
    val date: LocalDate,
    val stage: OrderStage,
    val status: String = "",
    val tripId: String = "",
    val shipperName: String = "",
    val recipientName: String = "",
) {
    val isCurrent: Boolean get() = stage != OrderStage.UPCOMING && stage != OrderStage.DELIVERED
    val isUpcoming: Boolean get() = stage == OrderStage.UPCOMING
    val isPast: Boolean get() = stage == OrderStage.DELIVERED
}

/** A load the driver can accept after searching a route. */
data class LoadOffer(
    val id: String,
    val source: Place,
    val destination: Place,
    val cargo: String,
    val weightKg: Int,
    val distanceKm: Int,
    val fareRupees: Int,
    val pickupDate: LocalDate,
)

/** Extra driver details shown on the Info screen (dummy for now, comes from the API later). */
data class DriverDetails(
    val phone: String,
    val licenseNumber: String,
    val licenseExpiry: LocalDate,
    val experienceYears: Int,
    val rating: Float,
    val totalTrips: Int,
    val bloodGroup: String,
)

data class PublishedRide(
    val tripId: String,
    val source: Place,
    val destination: Place,
    val vehicleId: String,
    val vehicleLabel: String,
    val remainingLoadKg: Double,
    val departureAt: LocalDateTime,
    val etaAt: LocalDateTime,
    val pricePerKg: Double,
    val maxDetourKm: Int,
    val allowsHazardous: Boolean,
    val status: String = "open",
)

enum class TrafficLevel { UNKNOWN, FREE_FLOW, MODERATE, HEAVY }

/**
 * One selectable route between source and destination, as returned by
 * `POST /routes/suggest-by-coordinates/` (ready or polled async job).
 *
 * [id] is the backend `TransitRoute` UUID sent back as `route_id` when
 * publishing the trip. [geometry] holds the route `LineString` as
 * (latitude, longitude) pairs for MapLibre, parsed from GeoJSON
 * [longitude, latitude] coordinates.
 */
data class RouteOption(
    val id: String,
    val distanceKm: Double,
    val durationMinutes: Double,
    val estimatedCostInr: Double? = null,
    val traffic: TrafficLevel = TrafficLevel.UNKNOWN,
    val viaCities: List<String> = emptyList(),
    val isRecommended: Boolean = false,
    val geometry: List<Pair<Double, Double>> = emptyList(),
    val isSliced: Boolean = false,
    val source: String? = null,
    val expiresOn: String? = null,
    val profile: String? = null,
)

enum class AppLanguage(val code: String, val nativeName: String) {
    ENGLISH("en", "English"),
    HINDI("hi", "हिन्दी"),
    PUNJABI("pa", "ਪੰਜਾਬੀ"),
}

enum class AppTheme { SYSTEM, LIGHT, DARK }
