package com.partload.driver.data.transit

import android.util.Log
import com.partload.driver.data.remote.TransitAddressCreateRequest
import com.partload.driver.data.remote.TransitApi
import com.partload.driver.data.remote.TripActionRequest
import com.partload.driver.data.remote.TripCreateRequest
import com.partload.driver.data.remote.VehicleDto
import com.partload.driver.data.repository.LocationRepository
import com.partload.driver.domain.Place
import com.partload.driver.domain.Order
import com.partload.driver.domain.OrderStage
import com.partload.driver.domain.PublishedRide
import com.partload.driver.domain.RouteOption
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
import java.time.OffsetDateTime
import java.time.format.DateTimeFormatter
import java.util.Locale
import java.util.UUID
import kotlin.math.acos
import kotlin.math.cos
import kotlin.math.sin
import kotlin.math.sqrt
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

data class DriverSnapshot(
    val rides: List<PublishedRide>,
    val orders: List<Order>,
)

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

    /** Route alternatives for the Review step (time/cost/traffic/via cities). */
    suspend fun routeOptions(origin: Place, destination: Place): Result<List<RouteOption>>

    /**
     * One polling request: the driver's trips with each trip's orders
     * nested inside (backend trips/mine payload).
     */
    suspend fun driverSnapshot(): Result<DriverSnapshot>

    suspend fun acceptOrder(orderId: String): Result<Unit>

    suspend fun rejectOrder(orderId: String): Result<Unit>
}

@Singleton
class RemoteTripRepository @Inject constructor(
    private val api: TransitApi,
    private val json: Json,
    private val locations: LocationRepository,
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

    override suspend fun driverSnapshot(): Result<DriverSnapshot> = withContext(Dispatchers.IO) {
        try {
            val response = api.myTrips()
            val text = response.rawBodyText()
            if (!response.isSuccessful) {
                Log.e(TAG, "driver snapshot failed: HTTP ${response.code()} $text")
                Result.failure(response.toTripException(text, parseObject(text)))
            } else {
                val trips = parseResultsArray(text)
                val orders = trips.flatMap { trip ->
                    val nested = (trip as? JsonObject)?.get("orders") as? JsonArray ?: JsonArray(emptyList())
                    nested.mapNotNull { parseOrderItem(it as? JsonObject) }
                }
                Result.success(DriverSnapshot(rides = parseTripArray(trips), orders = orders))
            }
        } catch (e: CancellationException) {
            throw e
        } catch (e: IOException) {
            Log.e(TAG, "driver snapshot network error", e)
            Result.failure(TripException(TripFailure.Network))
        } catch (e: Exception) {
            Log.e(TAG, "driver snapshot failed", e)
            Result.failure(TripException(TripFailure.Server))
        }
    }

    private fun parseResultsArray(text: String): JsonArray {
        val root = try {
            json.parseToJsonElement(text)
        } catch (e: Exception) {
            return JsonArray(emptyList())
        }
        return when (root) {
            is JsonArray -> root
            is JsonObject -> root["results"] as? JsonArray ?: JsonArray(emptyList())
            else -> JsonArray(emptyList())
        }
    }

    override suspend fun acceptOrder(orderId: String): Result<Unit> =
        postOrderAction { api.acceptOrder(orderId, UUID.randomUUID().toString(), TripActionRequest()) }

    override suspend fun rejectOrder(orderId: String): Result<Unit> =
        postOrderAction { api.rejectOrder(orderId, UUID.randomUUID().toString(), TripActionRequest()) }

    private suspend fun postOrderAction(call: suspend () -> Response<okhttp3.ResponseBody>): Result<Unit> =
        withContext(Dispatchers.IO) {
            try {
                val response = call()
                val text = response.rawBodyText()
                val root = parseObject(text)
                val success = (root?.get("success") as? JsonPrimitive)?.booleanOrNull
                if (response.isSuccessful && success != false) {
                    Result.success(Unit)
                } else {
                    Log.e(TAG, "order action failed: HTTP ${response.code()} $text")
                    Result.failure(response.toTripException(text, root))
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: IOException) {
                Log.e(TAG, "order action network error", e)
                Result.failure(TripException(TripFailure.Network))
            } catch (e: Exception) {
                Log.e(TAG, "order action failed", e)
                Result.failure(TripException(TripFailure.Server))
            }
        }

    private fun parseOrderItem(item: JsonObject?): Order? {
            if (item == null) return null
            val id = item.stringField("id")?.takeIf { it.isNotBlank() } ?: return null
            val status = item.stringField("status")?.lowercase().orEmpty()
            val pickup = item["pickup"] as? JsonObject
            val drop = item["drop"] as? JsonObject
            val distanceKm = haversineKm(
                pickup?.doubleField("latitude") ?: 0.0,
                pickup?.doubleField("longitude") ?: 0.0,
                drop?.doubleField("latitude") ?: 0.0,
                drop?.doubleField("longitude") ?: 0.0,
            )
            val cargoText = (item["cargo_items"] as? JsonArray)
                ?.mapNotNull { cargo ->
                    val c = cargo as? JsonObject ?: return@mapNotNull null
                    c.stringField("description")?.takeIf { it.isNotBlank() }
                        ?: c.stringField("category_name")
                }
                ?.joinToString(" · ")
                .orEmpty()
            return Order(
                id = id,
                source = item.placeField("pickup"),
                destination = item.placeField("drop"),
                cargo = cargoText.ifBlank { "Parcel" },
                weightKg = (item.doubleField("total_weight_kg") ?: 0.0).toInt(),
                distanceKm = distanceKm.toInt(),
                fareRupees = (item.doubleField("price") ?: 0.0).toInt(),
                date = parseBackendDateTime(item.stringField("created")).toLocalDate(),
                stage = when (status) {
                    "requested" -> OrderStage.REQUESTED
                    "accepted" -> OrderStage.UPCOMING
                    "picked_up" -> OrderStage.ON_THE_WAY
                    "delivered" -> OrderStage.DELIVERED
                    "rejected", "cancelled", "expired", "bounced" -> OrderStage.REJECTED
                    else -> OrderStage.UPCOMING
                },
                status = status,
                tripId = item.stringField("trip_id").orEmpty(),
                shipperName = item.stringField("shipper_name").orEmpty(),
                recipientName = item.stringField("recipient_name").orEmpty(),
            )
    }

    private fun parseTripArray(array: JsonArray): List<PublishedRide> {
        return array.mapNotNull { element ->
            val item = element as? JsonObject ?: return@mapNotNull null
            val id = item.stringField("id")?.takeIf { it.isNotBlank() } ?: return@mapNotNull null
            val vehicle = item["vehicle"] as? JsonObject
            val vehicleLabel = listOfNotNull(
                vehicle?.stringField("registration_number"),
                vehicle?.stringField("make_model"),
            ).filter { it.isNotBlank() }.joinToString(" · ")
                .ifBlank { item.stringField("vehicle_name").orEmpty() }
            PublishedRide(
                tripId = id,
                source = item.placeField("origin"),
                destination = item.placeField("destination"),
                vehicleId = vehicle?.stringField("id").orEmpty(),
                vehicleLabel = vehicleLabel,
                remainingLoadKg = item.doubleField("remaining_weight_kg") ?: 0.0,
                departureAt = parseBackendDateTime(item.stringField("departure_at")),
                etaAt = parseBackendDateTime(item.stringField("eta")),
                pricePerKg = item.doubleField("price_per_kg") ?: 0.0,
                maxDetourKm = item.stringField("max_detour_km")?.toIntOrNull() ?: 5,
                allowsHazardous = (item["allows_hazardous"] as? JsonPrimitive)?.booleanOrNull ?: false,
                status = item.stringField("status")?.lowercase() ?: "open",
            )
        }
    }

    private fun JsonObject.stringField(name: String): String? =
        (this[name] as? JsonPrimitive)?.contentOrNull

    private fun JsonObject.doubleField(name: String): Double? =
        stringField(name)?.toDoubleOrNull()

    private fun JsonObject.placeField(name: String): Place {
        val obj = this[name] as? JsonObject
        return Place(
            city = obj?.stringField("city").orEmpty(),
            state = obj?.stringField("state").orEmpty(),
        )
    }

    private fun parseBackendDateTime(value: String?): LocalDateTime {
        if (value.isNullOrBlank()) return LocalDateTime.MIN
        return runCatching { LocalDateTime.parse(value) }
            .recoverCatching { OffsetDateTime.parse(value).toLocalDateTime() }
            .getOrDefault(LocalDateTime.MIN)
    }

    override suspend fun routeOptions(origin: Place, destination: Place): Result<List<RouteOption>> =
        withContext(Dispatchers.IO) {
            try {
                // TODO(backend): replace with the route-options endpoint
                // returning per-alternative distance_km, duration_minutes,
                // estimated_cost_inr, traffic_level, via_cities and
                // geometry. Until then derive one straight-line estimate:
                // road distance ~= 1.35x crow-flies, HGV average 45 km/h.
                val o = PlaceCoordinates.coordsFor(origin)
                val d = PlaceCoordinates.coordsFor(destination)
                val straightKm = haversineKm(o.latitude, o.longitude, d.latitude, d.longitude)
                val roadKm = straightKm * 1.35
                val minutes = roadKm / 45.0 * 60.0
                val via = corridorCities(origin, destination, o.latitude, o.longitude, d.latitude, d.longitude)
                Result.success(
                    listOf(
                        RouteOption(
                            id = "straight",
                            distanceKm = roadKm,
                            durationMinutes = minutes,
                            estimatedCostInr = roadKm * 16.0,
                            viaCities = via,
                            isRecommended = true,
                        ),
                    ),
                )
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                Log.e(TAG, "route options failed", e)
                Result.failure(TripException(TripFailure.Server))
            }
        }

    private fun haversineKm(lat1: Double, lng1: Double, lat2: Double, lng2: Double): Double {
        val dLat = Math.toRadians(lat2 - lat1)
        val dLng = Math.toRadians(lng2 - lng1)
        val a = sin(dLat / 2) * sin(dLat / 2) +
            cos(Math.toRadians(lat1)) * cos(Math.toRadians(lat2)) * sin(dLng / 2) * sin(dLng / 2)
        return 2 * 6371.0 * Math.asin(sqrt(a).coerceIn(0.0, 1.0))
    }

    /** Known cities lying in a corridor around the straight origin->destination line. */
    private suspend fun corridorCities(
        origin: Place,
        destination: Place,
        oLat: Double,
        oLng: Double,
        dLat: Double,
        dLng: Double,
    ): List<String> {
        val cosLat = cos(Math.toRadians((oLat + dLat) / 2))
        fun x(lng: Double) = Math.toRadians(lng - oLng) * 6371.0 * cosLat
        fun y(lat: Double) = Math.toRadians(lat - oLat) * 6371.0
        val bx = x(dLng)
        val by = y(dLat)
        val segmentLen2 = bx * bx + by * by
        if (segmentLen2 == 0.0) return emptyList()
        return locations.places()
            .filter { it != origin && it != destination && PlaceCoordinates.hasExactCity(it.city, it.state) }
            .mapNotNull { place ->
                val geo = PlaceCoordinates.forPlace(place.city, place.state)
                val px = x(geo.longitude)
                val py = y(geo.latitude)
                val t = (px * bx + py * by) / segmentLen2
                if (t !in 0.03..0.97) return@mapNotNull null
                val perpKm = sqrt((px - t * bx) * (px - t * bx) + (py - t * by) * (py - t * by))
                if (perpKm <= 45.0) t to place.city else null
            }
            .sortedBy { it.first }
            .map { it.second }
            .distinct()
            .take(10)
    }

    private suspend fun resolveAddress(place: Place): String {
        synchronized(addressCache) { addressCache[place] }?.let { return it }
        val geo = PlaceCoordinates.coordsFor(place)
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
