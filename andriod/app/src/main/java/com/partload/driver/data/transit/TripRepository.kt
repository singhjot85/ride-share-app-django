package com.partload.driver.data.transit

import android.util.Log
import com.partload.driver.data.remote.CoordinateDto
import com.partload.driver.data.remote.RouteSuggestByCoordinatesRequest
import com.partload.driver.data.remote.RouteSuggestRequest
import com.partload.driver.data.remote.TransitAddressCreateRequest
import com.partload.driver.data.remote.TransitApi
import com.partload.driver.data.remote.TripActionRequest
import com.partload.driver.data.remote.TripCreateRequest
import com.partload.driver.data.remote.VehicleDto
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
    val routeId: String,
    val departureAt: LocalDateTime,
    val etaAt: LocalDateTime,
    val totalWeightKg: Double,
    val pricePerKg: Double,
    val maxDetourKm: Int,
    val allowsHazardous: Boolean,
)

enum class TripFailure {
    Network, Unauthorized, NotDriver, VehicleMissing, AddressFailed, InvalidTrip, Server,
    RouteUnavailable, RouteExpired, RouteMismatch, Timeout,
}

sealed interface RouteSuggestionResult {
    data class Ready(val routes: List<RouteOption>) : RouteSuggestionResult
    data class Pending(val jobId: String) : RouteSuggestionResult
    data class Failed(val detail: String?) : RouteSuggestionResult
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

    /**
     * Request route suggestions for raw pin coordinates
     * (`POST /routes/suggest-by-coordinates/`). Returns [RouteSuggestionResult.Ready]
     * on a cache hit or [RouteSuggestionResult.Pending] when the backend queued a
     * Celery job that must be polled via [routeSuggestionStatus].
     */
    suspend fun routeSuggestions(
        origin: Place,
        destination: Place,
        limit: Int = 3,
    ): Result<RouteSuggestionResult>

    /** Route suggestions using already-created saved address IDs (`/routes/suggest/`). */
    suspend fun routeSuggestionsByIds(
        originId: String,
        destinationId: String,
        limit: Int = 3,
    ): Result<RouteSuggestionResult>

    /** One poll request for an async route-suggestion job. */
    suspend fun routeSuggestionStatus(jobId: String): Result<RouteSuggestionResult>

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
                    routeId = request.routeId,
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
            val response = api.customerTrips()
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

    private fun JsonObject.booleanField(name: String): Boolean? =
        (this[name] as? JsonPrimitive)?.booleanOrNull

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

    override suspend fun routeSuggestions(
        origin: Place,
        destination: Place,
        limit: Int,
    ): Result<RouteSuggestionResult> = withContext(Dispatchers.IO) {
        try {
            val savedIds = synchronized(addressCache) {
                (origin.id?.takeIf { it.isNotBlank() } ?: addressCache[origin]) to
                    (destination.id?.takeIf { it.isNotBlank() } ?: addressCache[destination])
            }
            val response = if (savedIds.first != null && savedIds.second != null) {
                Log.d(TAG, "POST /routes/suggest/ origin_id=${savedIds.first} destination_id=${savedIds.second}")
                api.suggestRoutes(
                    RouteSuggestRequest(
                        originId = savedIds.first!!,
                        destinationId = savedIds.second!!,
                        limit = limit,
                    )
                )
            } else {
                val o = PlaceCoordinates.coordsFor(origin)
                val d = PlaceCoordinates.coordsFor(destination)
                Log.d(
                    TAG,
                    "POST /routes/suggest-by-coordinates/ origin=(${o.latitude},${o.longitude}) " +
                        "destination=(${d.latitude},${d.longitude}) limit=$limit",
                )
                api.suggestRoutesByCoordinates(
                    RouteSuggestByCoordinatesRequest(
                        origin = CoordinateDto(latitude = o.latitude, longitude = o.longitude),
                        destination = CoordinateDto(latitude = d.latitude, longitude = d.longitude),
                        limit = limit,
                    )
                )
            }
            handleRouteSuggestionResponse(response)
        } catch (e: CancellationException) {
            throw e
        } catch (e: IOException) {
            Log.e(TAG, "route suggestions network error", e)
            Result.failure(TripException(TripFailure.Network))
        } catch (e: Exception) {
            Log.e(TAG, "route suggestions failed", e)
            Result.failure(TripException(TripFailure.Server))
        }
    }

    override suspend fun routeSuggestionsByIds(
        originId: String,
        destinationId: String,
        limit: Int,
    ): Result<RouteSuggestionResult> = withContext(Dispatchers.IO) {
        try {
            handleRouteSuggestionResponse(
                api.suggestRoutes(
                    RouteSuggestRequest(originId = originId, destinationId = destinationId, limit = limit)
                )
            )
        } catch (e: CancellationException) {
            throw e
        } catch (e: IOException) {
            Log.e(TAG, "route suggestions by id network error", e)
            Result.failure(TripException(TripFailure.Network))
        } catch (e: Exception) {
            Log.e(TAG, "route suggestions by id failed", e)
            Result.failure(TripException(TripFailure.Server))
        }
    }

    override suspend fun routeSuggestionStatus(jobId: String): Result<RouteSuggestionResult> =
        withContext(Dispatchers.IO) {
            try {
                handleRouteSuggestionResponse(api.routeSuggestionStatus(jobId))
            } catch (e: CancellationException) {
                throw e
            } catch (e: IOException) {
                Log.e(TAG, "route suggestion status network error", e)
                Result.failure(TripException(TripFailure.Network))
            } catch (e: Exception) {
                Log.e(TAG, "route suggestion status failed", e)
                Result.failure(TripException(TripFailure.Server))
            }
        }

    private fun handleRouteSuggestionResponse(
        response: Response<okhttp3.ResponseBody>,
    ): Result<RouteSuggestionResult> {
        val text = response.rawBodyText()
        val root = parseObject(text)
        if (!response.isSuccessful) {
            Log.e(TAG, "route suggestion failed: HTTP ${response.code()} $text")
            return Result.failure(response.toRouteException(text, root))
        }
        val parsed = parseRouteSuggestion(root)
        if (parsed == null) {
            Log.e(TAG, "unexpected route suggestion payload: HTTP ${response.code()} $text")
            return Result.failure(TripException(TripFailure.Server))
        }
        return Result.success(parsed)
    }

    private fun parseRouteSuggestion(root: JsonObject?): RouteSuggestionResult? {
        val obj = root ?: return null
        return when (obj.stringField("status")?.lowercase()) {
            "pending" -> obj.stringField("job_id")
                ?.takeIf { it.isNotBlank() }
                ?.let(RouteSuggestionResult::Pending)
            "failed" -> RouteSuggestionResult.Failed(
                obj.stringField("detail")?.takeIf { it.isNotBlank() },
            )
            "ready" -> RouteSuggestionResult.Ready(
                parseRouteOptions(obj["routes"] as? JsonArray),
            )
            else -> null
        }
    }

    private fun parseRouteOptions(array: JsonArray?): List<RouteOption> {
        if (array == null) return emptyList()
        return array.mapNotNull { element ->
            val obj = element as? JsonObject ?: return@mapNotNull null
            val routeId = obj.stringField("route_id")?.takeIf { it.isNotBlank() }
                ?: return@mapNotNull null
            // Backend sends GeoJSON [longitude, latitude]; RouteOption geometry
            // stores (latitude, longitude) pairs for MapLibre.
            val path = obj["path"] as? JsonObject
            val coordinates = path?.get("coordinates") as? JsonArray
            val geometry = coordinates?.mapNotNull { point ->
                val pair = point as? JsonArray ?: return@mapNotNull null
                val lng = (pair.getOrNull(0) as? JsonPrimitive)?.contentOrNull?.toDoubleOrNull()
                    ?: return@mapNotNull null
                val lat = (pair.getOrNull(1) as? JsonPrimitive)?.contentOrNull?.toDoubleOrNull()
                    ?: return@mapNotNull null
                lat to lng
            }.orEmpty()
            RouteOption(
                id = routeId,
                distanceKm = (obj.doubleField("distance_m") ?: 0.0) / 1000.0,
                durationMinutes = (obj.doubleField("duration_s") ?: 0.0) / 60.0,
                estimatedCostInr = null,
                geometry = geometry,
                isSliced = obj.booleanField("is_sliced") ?: false,
                source = obj.stringField("source")?.takeIf { it.isNotBlank() },
                expiresOn = obj.stringField("expires_on")?.takeIf { it.isNotBlank() },
                profile = obj.stringField("profile")?.takeIf { it.isNotBlank() },
            )
        }
    }

    private fun haversineKm(lat1: Double, lng1: Double, lat2: Double, lng2: Double): Double {
        val dLat = Math.toRadians(lat2 - lat1)
        val dLng = Math.toRadians(lng2 - lng1)
        val a = sin(dLat / 2) * sin(dLat / 2) +
            cos(Math.toRadians(lat1)) * cos(Math.toRadians(lat2)) * sin(dLng / 2) * sin(dLng / 2)
        return 2 * 6371.0 * Math.asin(sqrt(a).coerceIn(0.0, 1.0))
    }

    private suspend fun resolveAddress(place: Place): String {
        synchronized(addressCache) { addressCache[place] }?.let { return it }
        place.id?.takeIf { it.isNotBlank() }?.let { existingId ->
            synchronized(addressCache) { addressCache[place] = existingId }
            return existingId
        }
        val geo = PlaceCoordinates.coordsFor(place)
        val response = api.createAddress(
            TransitAddressCreateRequest(
                addressLine1 = place.addressLine.takeIf { it.isNotBlank() } ?: place.label,
                city = place.city,
                state = place.state,
                postalCode = place.postalCode?.takeIf { it.isNotBlank() } ?: geo.postalCode,
                latitude = geo.latitude,
                longitude = geo.longitude,
                geocoderPlaceId = place.geocoderPlaceId.orEmpty(),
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
            403 -> TripFailure.NotDriver
            404 -> if (isRouteFailure(parsed, detail)) {
                TripFailure.RouteExpired
            } else {
                TripFailure.VehicleMissing
            }
            400, 409, 422 -> if (isRouteFailure(parsed, detail)) {
                TripFailure.RouteMismatch
            } else {
                TripFailure.InvalidTrip
            }
            503 -> TripFailure.RouteUnavailable
            else -> TripFailure.Server
        }
        return TripException(failure, detail)
    }

    private fun Response<*>.toRouteException(text: String, root: JsonObject?): TripException {
        val detail = parseDetail(root, text)
        val failure = when (code()) {
            401 -> TripFailure.Unauthorized
            403 -> TripFailure.NotDriver
            404 -> TripFailure.RouteExpired
            503 -> TripFailure.RouteUnavailable
            400, 409, 422 -> TripFailure.InvalidTrip
            else -> TripFailure.Server
        }
        return TripException(failure, detail)
    }

    /** Selected route expired/missing (404) or no longer covers origin -> destination (400). */
    private fun isRouteFailure(root: JsonObject?, detail: String?): Boolean {
        if (root?.containsKey("route_id") == true) return true
        val message = detail ?: return false
        return message.contains("route", ignoreCase = true)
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
