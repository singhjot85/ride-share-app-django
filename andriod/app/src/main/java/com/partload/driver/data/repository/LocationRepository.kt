package com.partload.driver.data.repository

import com.partload.driver.data.remote.TransitApi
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

/** Place suggestions from the backend address search (API data only, no local dataset). */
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
            fun field(name: String): String? = (obj[name] as? JsonPrimitive)?.contentOrNull
            val city = field("city")?.takeIf { it.isNotBlank() } ?: return@mapNotNull null
            Place(
                city = city,
                state = field("state").orEmpty(),
                latitude = field("latitude")?.toDoubleOrNull(),
                longitude = field("longitude")?.toDoubleOrNull(),
            )
        }.distinctBy { it.label }
    }
}
