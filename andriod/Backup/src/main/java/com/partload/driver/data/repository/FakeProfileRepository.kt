package com.partload.driver.data.repository

import android.content.Context
import android.graphics.Bitmap
import androidx.compose.ui.graphics.asAndroidBitmap
import com.partload.driver.domain.DriverProfile
import com.partload.driver.domain.ProfileRepository
import com.partload.driver.domain.VehicleInfo
import com.partload.driver.util.loadAvatar
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.withContext
import java.io.File
import java.time.LocalDate
import javax.inject.Inject
import javax.inject.Singleton

@Singleton
class FakeProfileRepository @Inject constructor(
    @ApplicationContext private val context: Context,
) : ProfileRepository {

    private val prefs = context.getSharedPreferences("profile_prefs", Context.MODE_PRIVATE)
    private val photoFile get() = File(context.filesDir, "profile_photo.jpg")

    private val _profile = MutableStateFlow(loadSaved())
    override val profile: StateFlow<DriverProfile?> = _profile.asStateFlow()

    // DEMO DATA: remove once the vehicle documents screen calls saveVehicle() with real values.
    private val _vehicle = MutableStateFlow<VehicleInfo?>(demoVehicle())
    override val vehicle: StateFlow<VehicleInfo?> = _vehicle.asStateFlow()

    private fun loadSaved(): DriverProfile? {
        val first = prefs.getString("first", null) ?: return null
        return DriverProfile(
            firstName = first,
            lastName = prefs.getString("last", "") ?: "",
            photoPath = photoFile.takeIf { it.exists() }?.absolutePath,
            isVerified = false, // becomes true when an admin approves (backend step)
        )
    }

    override suspend fun saveProfile(firstName: String, lastName: String, photoUri: String?) {
        val path = withContext(Dispatchers.IO) {
            if (photoUri == null) {
                photoFile.delete()
                null
            } else {
                copyPhoto(photoUri)
            }
        }
        prefs.edit().putString("first", firstName).putString("last", lastName).apply()
        _profile.value = DriverProfile(firstName, lastName, path, isVerified = false)
    }

    override fun saveVehicle(vehicle: VehicleInfo) {
        _vehicle.value = vehicle
    }

    private suspend fun copyPhoto(uri: String): String? {
        val bitmap = loadAvatar(context, uri, 512)?.asAndroidBitmap() ?: return null
        return runCatching {
            photoFile.outputStream().use { bitmap.compress(Bitmap.CompressFormat.JPEG, 85, it) }
            photoFile.absolutePath
        }.getOrNull()
    }

    private fun demoVehicle(): VehicleInfo {
        val today = LocalDate.now()
        return VehicleInfo(
            number = "MH 12 RN 8492",
            type = "Tata Prima 3530.K",
            capacityKg = 1200,
            rcExpiry = today.plusYears(2),
            pucExpiry = today.plusDays(20),     // shows "expires soon"
            insuranceExpiry = today.plusMonths(7),
            fitnessExpiry = today.plusYears(1),
            permitExpiry = today.minusDays(5),  // shows "expired"
        )
    }
}
