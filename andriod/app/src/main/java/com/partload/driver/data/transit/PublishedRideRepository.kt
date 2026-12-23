package com.partload.driver.data.transit

import android.content.Context
import com.partload.driver.domain.Place
import com.partload.driver.domain.PublishedRide
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.serialization.Serializable
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.Json
import java.time.LocalDateTime
import javax.inject.Inject
import javax.inject.Singleton

@Serializable
private data class StoredRide(
    val tripId: String,
    val sourceCity: String,
    val sourceState: String,
    val destinationCity: String,
    val destinationState: String,
    val vehicleId: String,
    val vehicleLabel: String,
    val remainingLoadKg: Double,
    val departureAt: String,
    val etaAt: String,
    val pricePerKg: Double,
    val maxDetourKm: Int,
    val allowsHazardous: Boolean,
    val status: String,
)

@Singleton
class PublishedRideRepository @Inject constructor(
    @ApplicationContext context: Context,
    private val json: Json,
) {
    private val prefs = context.getSharedPreferences("published_rides", Context.MODE_PRIVATE)

    private val _rides = MutableStateFlow(load())
    val rides: StateFlow<List<PublishedRide>> = _rides.asStateFlow()

    fun add(ride: PublishedRide) {
        upsert(ride)
    }

    /** Replace the locally saved list with the backend's authoritative list. */
    fun replaceAll(rides: List<PublishedRide>) {
        persist(sorted(rides))
    }

    fun replace(oldTripId: String, ride: PublishedRide) {
        _rides.value = _rides.value.filter { it.tripId != oldTripId } + ride
        persist(sorted(_rides.value))
    }

    fun remove(tripId: String) {
        _rides.value = _rides.value.filter { it.tripId != tripId }
        persist(_rides.value)
    }

    fun clear() {
        _rides.value = emptyList()
        prefs.edit().remove(KEY).apply()
    }

    private fun upsert(ride: PublishedRide) {
        _rides.value = sorted(_rides.value.filter { it.tripId != ride.tripId } + ride)
        persist(_rides.value)
    }

    private fun sorted(rides: List<PublishedRide>): List<PublishedRide> =
        rides.sortedBy { it.departureAt }

    private fun load(): List<PublishedRide> {
        val text = prefs.getString(KEY, null) ?: return emptyList()
        return try {
            json.decodeFromString(ListSerializer(StoredRide.serializer()), text)
                .map { it.toDomain() }
        } catch (e: Exception) {
            emptyList()
        }
    }

    private fun persist(rides: List<PublishedRide>) {
        _rides.value = rides
        val stored = rides.map { it.toStored() }
        prefs.edit()
            .putString(KEY, json.encodeToString(ListSerializer(StoredRide.serializer()), stored))
            .apply()
    }

    private fun PublishedRide.toStored() = StoredRide(
        tripId = tripId,
        sourceCity = source.city,
        sourceState = source.state,
        destinationCity = destination.city,
        destinationState = destination.state,
        vehicleId = vehicleId,
        vehicleLabel = vehicleLabel,
        remainingLoadKg = remainingLoadKg,
        departureAt = departureAt.toString(),
        etaAt = etaAt.toString(),
        pricePerKg = pricePerKg,
        maxDetourKm = maxDetourKm,
        allowsHazardous = allowsHazardous,
        status = status,
    )

    private fun StoredRide.toDomain() = PublishedRide(
        tripId = tripId,
        source = Place(sourceCity, sourceState),
        destination = Place(destinationCity, destinationState),
        vehicleId = vehicleId,
        vehicleLabel = vehicleLabel,
        remainingLoadKg = remainingLoadKg,
        departureAt = runCatching { LocalDateTime.parse(departureAt) }.getOrDefault(LocalDateTime.MIN),
        etaAt = runCatching { LocalDateTime.parse(etaAt) }.getOrDefault(LocalDateTime.MIN),
        pricePerKg = pricePerKg,
        maxDetourKm = maxDetourKm,
        allowsHazardous = allowsHazardous,
        status = status,
    )

    private companion object {
        const val KEY = "rides_v1"
    }
}
