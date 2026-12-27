package com.partload.driver.data.repository

import com.partload.driver.data.remote.TransitAddressCreateRequest
import com.partload.driver.data.remote.TransitApi
import com.partload.driver.domain.AddressDraft
import com.partload.driver.domain.Place
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import javax.inject.Inject
import javax.inject.Singleton

/** Place suggestions from the backend address search (saved + Photon places). */
@Singleton
class LocationRepository @Inject constructor(
    private val api: TransitApi,
    private val json: Json,
) {
    suspend fun search(query: String): List<Place> = withContext(Dispatchers.IO) {
        val q = query.trim()
        if (q.length < 2) return@withContext emptyList()
        try {
            val response = api.searchAddresses(q)
            if (!response.isSuccessful) return@withContext emptyList()
            parsePlaces(response.body()?.string().orEmpty())
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            emptyList()
        }
    }

    private fun parsePlaces(text: String): List<Place> {
        val root = try {
            json.parseToJsonElement(text)
        } catch (e: Exception) {
            return emptyList()
        }
        val array = when (root) {
            is JsonArray -> root
            is JsonObject -> root["results"] as? JsonArray ?: JsonArray(emptyList())
            else -> JsonArray(emptyList())
        }
        return array.mapNotNull { element ->
            val obj = element as? JsonObject ?: return@mapNotNull null
            fun field(name: String): String? =
                (obj[name] as? JsonPrimitive)?.contentOrNull?.trim()?.takeIf { it.isNotEmpty() }

            val addressLine = field("address_line_1")
            val city = field("city") ?: addressLine ?: return@mapNotNull null
            Place(
                city = city,
                state = field("state").orEmpty(),
                latitude = field("latitude")?.toDoubleOrNull(),
                longitude = field("longitude")?.toDoubleOrNull(),
                name = field("name") ?: addressLine,
                postalCode = field("postal_code"),
                id = field("id"),
                addressLine1 = addressLine,
                geocoderPlaceId = field("geocoder_place_id"),
            )
        }
            // LazyColumn keys and selection lists use the label; keep it unique.
            .distinctBy { listOf(it.id.orEmpty(), it.geocoderPlaceId.orEmpty(), it.label, it.latitude, it.longitude).joinToString("|") }
    }

    /** Create a saved TransitAddress from edited confirmation fields. */
    suspend fun createAddress(draft: AddressDraft): Result<Place> = withContext(Dispatchers.IO) {
        try {
            val response = api.createAddress(
                TransitAddressCreateRequest(
                    addressLine1 = draft.addressLine1,
                    city = draft.city,
                    state = draft.state,
                    postalCode = draft.postalCode,
                    latitude = draft.latitude,
                    longitude = draft.longitude,
                    geocoderPlaceId = draft.geocoderPlaceId,
                )
            )
            val dto = response.body()
            if (!response.isSuccessful || dto == null) {
                Result.failure(IllegalStateException("create address failed: HTTP ${response.code()}"))
            } else {
                Result.success(
                    Place(
                        id = dto.id,
                        addressLine1 = draft.addressLine1,
                        city = dto.city?.takeIf { it.isNotBlank() } ?: draft.city,
                        state = dto.state?.takeIf { it.isNotBlank() } ?: draft.state,
                        latitude = draft.latitude,
                        longitude = draft.longitude,
                        name = draft.name?.takeIf { it.isNotBlank() } ?: draft.addressLine1,
                        postalCode = draft.postalCode.takeIf { it.isNotBlank() },
                        geocoderPlaceId = draft.geocoderPlaceId.takeIf { it.isNotBlank() },
                    )
                )
            }
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            Result.failure(IllegalStateException("Couldn't save address", e))
        }
    }
}
