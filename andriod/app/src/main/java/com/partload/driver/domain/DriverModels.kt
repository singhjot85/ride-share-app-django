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
) {
    val label: String get() = "$city, $state"
}

interface ProfileRepository {
    val profile: StateFlow<DriverProfile?>
    val vehicle: StateFlow<VehicleInfo?>
    suspend fun saveProfile(firstName: String, lastName: String, photoUri: String?)
    fun saveVehicle(vehicle: VehicleInfo)
}
