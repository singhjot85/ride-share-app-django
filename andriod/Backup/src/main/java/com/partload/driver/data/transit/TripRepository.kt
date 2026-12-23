package com.partload.driver.data.transit

import android.util.Log
import com.partload.driver.data.remote.TransitAddressCreateRequest
import com.partload.driver.data.remote.TransitApi
import com.partload.driver.data.remote.TripActionRequest
import com.partload.driver.data.remote.TripCreateRequest
import com.partload.driver.data.remote.VehicleDto
import com.partload.driver.domain.Place
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import retrofit2.Response
import java.io.IOException
import java.time.LocalDateTime
import java.time.format.DateTimeFormatter
import java.util.Locale
import java.util.UUID
import javax.inject.Inject
import javax.inject.Singleton

data class BackendVehicle(
    val id: String,
    val registrationNumber: String,
    val makeModel: String,
    val capacityKg: Double?,
) {
    val label: String get() = listOf(registrationNumber, makeModel).filter { it.isNotBlank() }.joinToString(" · ")
}

data class PublishTripRequest(
    val vehicleId: String,
    val origin: Place,
    val destination: Place,
    val departureAt: LocalDateTime,
    val etaAt: LocalDateTime,
    val totalWeightKg: Double,
    val pricePerKg: Double,
    val maxDetourKm: Int,
    val allowsHazardous: Boolean,
)

enum class TripFailure {
    Network, Unauthorized, NotDriver, VehicleMissing, AddressFailed, InvalidTrip, Server,
}

class TripException(
    val failure: TripFailure,
    val backendMessage: String? = null,
) : Exception(backendMessage ?: failure.name)

interface TripRepository {
    suspend fun vehicles(): Result<List<BackendVehicle>>

    /** Returns the new trip id on success. */
    suspend fun publish(request: PublishTripRequest): Result<String>

    suspend fun cancel(tripId: String): Result<Unit>
}

@Singleton
class RemoteTripRepository @Inject constructor(
    private val api: TransitApi,
    private val json: Json,
) : TripRepository {

    private val addressCache = mutableMapOf<Place, String>()

    override suspend fun vehicles(): Result<List<BackendVehicle>> = try {
        val response = api.vehicles()
        if (!response.isSuccessful) {
            Result.failure(response.toTripException())
        } else {
            val text = response.body()?.string().orEmpty()
            Result.success(parseVehicles(text))
        }
    } catch (e: CancellationException) {
        throw e
    } catch (e: IOException) {
        Log.e(TAG, "vehicles network error", e)
        Result.failure(TripException(TripFailure.Network))
    } catch (e: Exception) {
        Log.e(TAG, "vehicles failed", e)
        Result.failure(TripException(TripFailure.Server))
    }

    override suspend fun publish(request: PublishTripRequest): Result<String> =
        withContext(Dispatchers.IO) {
            try {
                val originId = resolveAddress(request.origin)
                val destinationId = resolveAddress(request.destination)
                val body = TripCreateRequest(
                    vehicleId = request.vehicleId,
                    originId = originId,
                    destinationId = destinationId,
                    departureAt = formatDateTime(request.departureAt),
                    eta = formatDateTime(request.etaAt),
                    totalWeightKg = formatDecimal(request.totalWeightKg),
                    pricePerKg = formatDecimal(request.pricePerKg),
                    maxDetourKm = request.maxDetourKm,
                    allowsHazardous = request.allowsHazardous,
                )
                val response = api.createTrip(UUID.randomUUID().toString(), body)
                val text = response.rawBodyText()
                val root = parseObject(text)
                val success = (root?.get("success") as? JsonPrimitive)?.booleanOrNull
                val tripId = ((root?.get("data") as? JsonObject)?.get("trip_id") as? JsonPrimitive)?.contentOrNull
                if (response.isSuccessful && success != false && !tripId.isNullOrBlank()) {
                    Result.success(tripId)
                } else {
                    Log.e(TAG, "publish trip failed: HTTP ${response.code()} $text")
                    Result.failure(response.toTripException(text, root))
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: TripException) {
                Result.failure(e)
            } catch (e: IOException) {
                Log.e(TAG, "publish trip network error", e)
                Result.failure(TripException(TripFailure.Network))
            } catch (e: Exception) {
                Log.e(TAG, "publish trip failed", e)
                Result.failure(TripException(TripFailure.Server))
            }
        }

    override suspend fun cancel(tripId: String): Result<Unit> = withContext(Dispatchers.IO) {
        try {
            val response = api.cancelTrip(
                tripId = tripId,
                idempotencyKey = UUID.randomUUID().toString(),
                body = TripActionRequest(),
            )
            val text = response.rawBodyText()
            val root = parseObject(text)
            val success = (root?.get("success") as? JsonPrimitive)?.booleanOrNull
            if (response.isSuccessful && success != false) {
                Result.success(Unit)
            } else {
                Log.e(TAG, "cancel trip failed: HTTP ${response.code()} $text")
                Result.failure(response.toTripException(text, root))
            }
        } catch (e: CancellationException) {
            throw e
        } catch (e: IOException) {
            Log.e(TAG, "cancel trip network error", e)
            Result.failure(TripException(TripFailure.Network))
        } catch (e: Exception) {
            Log.e(TAG, "cancel trip failed", e)
            Result.failure(TripException(TripFailure.Server))
        }
    }

    private suspend fun resolveAddress(place: Place): String {
        synchronized(addressCache) { addressCache[place] }?.let { return it }
        val geo = PlaceCoordinates.forPlace(place.city, place.state)
        val response = api.createAddress(
            TransitAddressCreateRequest(
                addressLine1 = "${place.city}, ${place.state}",
                city = place.city,
                state = place.state,
                postalCode = geo.postalCode,
                latitude = geo.latitude,
                longitude = geo.longitude,
            )
        )
        val dto = response.body()
        if (!response.isSuccessful || dto == null) {
            Log.e(TAG, "create address ${place.label} failed: HTTP ${response.code()}")
            throw response.toTripException(failure = TripFailure.AddressFailed)
        }
        synchronized(addressCache) { addressCache[place] = dto.id }
        return dto.id
    }

    private fun parseVehicles(text: String): List<BackendVehicle> {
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
            try {
                json.decodeFromJsonElement(VehicleDto.serializer(), element).toDomain()
            } catch (e: Exception) {
                null
            }
        }.filter { it.id.isNotBlank() }
    }

    private fun VehicleDto.toDomain(): BackendVehicle = BackendVehicle(
        id = id,
        registrationNumber = registrationNumber.orEmpty(),
        makeModel = makeModel.orEmpty(),
        capacityKg = capacityWeightKg?.toDoubleOrNull(),
    )

    private fun Response<*>.rawBodyText(): String = try {
        val body = if (isSuccessful) body() else errorBody()
        (body as? okhttp3.ResponseBody)?.string().orEmpty()
    } catch (e: Exception) {
        ""
    }

    private fun parseObject(text: String): JsonObject? = try {
        json.parseToJsonElement(text) as? JsonObject
    } catch (e: Exception) {
        null
    }

    private fun Response<*>.toTripException(
        text: String? = null,
        root: JsonObject? = null,
    ): TripException {
        val bodyText = text ?: try {
            errorBody()?.string().orEmpty()
        } catch (e: Exception) {
            ""
        }
        val parsed = root ?: parseObject(bodyText)
        val detail = parseDetail(parsed, bodyText)
        val failure = when (code()) {
            401 -> TripFailure.Unauthorized
            403 -> if (detail?.contains("driver", ignoreCase = true) == true) {
                TripFailure.NotDriver
            } else {
                TripFailure.InvalidTrip
            }
            404 -> TripFailure.VehicleMissing
            400, 409, 422 -> TripFailure.InvalidTrip
            else -> TripFailure.Server
        }
        return TripException(failure, detail)
    }

    private fun Response<*>.toTripException(failure: TripFailure): TripException {
        val text = errorText()
        return TripException(failure, parseDetail(parseObject(text), text))
    }

    private fun Response<*>.errorText(): String = try {
        errorBody()?.string().orEmpty()
    } catch (e: Exception) {
        ""
    }

    private fun parseDetail(root: JsonObject?, text: String): String? {
        val fromRoot = (root?.get("detail") as? JsonPrimitive)?.contentOrNull?.takeIf { it.isNotBlank() }
            ?: (root?.get("reason_code") as? JsonPrimitive)?.contentOrNull?.takeIf { it.isNotBlank() }
            ?: root?.entries?.firstOrNull { (key, _) ->
                key !in setOf("success", "status", "reason_code", "replayed", "event_id", "data")
            }?.let { (_, element) ->
                when (element) {
                    is JsonPrimitive -> element.contentOrNull
                    is JsonArray -> (element.firstOrNull() as? JsonPrimitive)?.contentOrNull
                    else -> null
                }
            }
        return fromRoot?.takeIf { it.isNotBlank() }?.take(300)
            ?: text.takeIf { it.isNotBlank() }?.take(300)
    }

    private fun formatDecimal(value: Double): String = String.format(Locale.US, "%.2f", value)

    private fun formatDateTime(value: LocalDateTime): String = value.format(DateTimeFormatter.ofPattern("yyyy-MM-dd'T'HH:mm:ss"))

    private companion object {
        const val TAG = "RemoteTrips"
    }
}
