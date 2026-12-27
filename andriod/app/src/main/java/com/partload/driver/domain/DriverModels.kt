package com.partload.driver.domain

import kotlinx.coroutines.flow.StateFlow
import java.time.LocalDate

data class DriverProfile(
    val firstName: String,
    val lastName: String,
    val photoPath: String?,   // app-private file, not the picker Uri
    val isVerified: Boolean,
) {
    val fullName: String get() = "$firstName $lastName".trim()
    val initials: String
        get() = listOf(firstName, lastName).mapNotNull { it.firstOrNull()?.uppercaseChar() }
            .joinToString("").ifEmpty { "D" }
}

data class VehicleInfo(
    val number: String,
    val type: String,
    val capacityKg: Int,
    val rcExpiry: LocalDate?,
    val pucExpiry: LocalDate?,         // pollution certificate
    val insuranceExpiry: LocalDate?,
    val fitnessExpiry: LocalDate?,
    val permitExpiry: LocalDate?,
)

data class Place(
    val city: String,
    val state: String,
    val latitude: Double? = null,
    val longitude: Double? = null,
    /** POI/locality name from the geocoder (e.g. "Gateway of India"). */
    val name: String? = null,
    val postalCode: String? = null,
    /** Saved TransitAddress UUID when this place came from (or was saved to) the API. */
    val id: String? = null,
    /** Editable first address line used for confirmation and saving. */
    val addressLine1: String? = null,
    /** Provider place identifier (e.g. OSM `node:123`) for confirmed suggestions. */
    val geocoderPlaceId: String? = null,
) {
    val title: String get() = name?.trim()?.takeIf { it.isNotEmpty() } ?: city

    /** True for saved TransitAddress rows; false for raw provider suggestions. */
    val isSaved: Boolean get() = !id.isNullOrBlank()

    /** First address line shown in the confirmation form. */
    val addressLine: String
        get() = addressLine1?.trim()?.takeIf { it.isNotEmpty() } ?: title

    val subtitle: String
        get() = listOfNotNull(
            city.takeIf { it.isNotBlank() && !it.equals(title, ignoreCase = true) },
            state.takeIf { it.isNotBlank() },
            postalCode?.takeIf { it.isNotBlank() },
        ).joinToString(", ")

    val label: String
        get() = listOf(title, city, state)
            .filter { it.isNotBlank() }
            .distinctBy { it.lowercase() }
            .joinToString(", ")
}

/** Editable address fields captured before creating a TransitAddress. */
data class AddressDraft(
    val addressLine1: String,
    val city: String,
    val state: String,
    val postalCode: String,
    val latitude: Double,
    val longitude: Double,
    val geocoderPlaceId: String = "",
    val name: String? = null,
)

interface ProfileRepository {
    val profile: StateFlow<DriverProfile?>
    val vehicle: StateFlow<VehicleInfo?>
    suspend fun saveProfile(firstName: String, lastName: String, photoUri: String?)
    fun saveVehicle(vehicle: VehicleInfo)
}
