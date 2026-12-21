package com.partload.driver.data.repository

import android.content.Context
import com.partload.driver.domain.Place
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import javax.inject.Inject
import javax.inject.Singleton

@Serializable
private data class StateDto(val name: String, val cities: List<String>)

@Serializable
private data class LocationsDto(val states: List<StateDto>)

@Singleton
class LocationRepository @Inject constructor(
    @ApplicationContext private val context: Context,
    private val json: Json,
) {
    @Volatile
    private var cache: List<Place>? = null

    suspend fun places(): List<Place> = cache ?: withContext(Dispatchers.IO) {
        val text = context.assets.open("india_locations.json").bufferedReader().use { it.readText() }
        json.decodeFromString<LocationsDto>(text).states
            .flatMap { s -> s.cities.map { Place(city = it, state = s.name) } }
            .sortedBy { it.city.lowercase() }
            .also { cache = it }
    }
}
