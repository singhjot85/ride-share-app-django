package com.partload.driver.data.remote

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import okhttp3.ResponseBody
import retrofit2.Response
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.Header
import retrofit2.http.POST
import retrofit2.http.Path
import retrofit2.http.Query

object TransitPaths {
    const val VEHICLES = "/api/transit/v1/vehicles/"
    const val ADDRESSES = "/api/transit/v1/addresses/"
    const val TRIPS = "/api/transit/v1/trips/"
    const val TRIP_CANCEL = "/api/transit/v1/trips/{id}/cancel/"

    /** Customer history: own trips with nested orders (polled by the app). */
    const val CUSTOMER_TRIPS = "/api/transit/v1/trips/customer/"

    /** Saved addresses plus backend Photon place suggestions. */
    const val ADDRESS_SEARCH = "/api/transit/v1/addresses/fuzzy-search/"

    const val ORDER_ACCEPT = "/api/transit/v1/orders/{id}/accept/"
    const val ORDER_REJECT = "/api/transit/v1/orders/{id}/reject/"

    const val ROUTES_SUGGEST = "/api/transit/v1/routes/suggest/"
    const val ROUTES_SUGGEST_BY_COORDINATES = "/api/transit/v1/routes/suggest-by-coordinates/"
    const val ROUTES_SUGGEST_STATUS = "/api/transit/v1/routes/suggest/{job_id}/"
}

@Serializable
data class CoordinateDto(
    val latitude: Double,
    val longitude: Double,
)

@Serializable
data class RouteSuggestRequest(
    @SerialName("origin_id") val originId: String,
    @SerialName("destination_id") val destinationId: String,
    val limit: Int = 3,
)

@Serializable
data class RouteSuggestByCoordinatesRequest(
    val origin: CoordinateDto,
    val destination: CoordinateDto,
    val limit: Int = 3,
)

@Serializable
data class TripActionRequest(val reason: String = "")

@Serializable
data class VehicleDto(
    val id: String,
    @SerialName("registration_number") val registrationNumber: String? = null,
    @SerialName("make_model") val makeModel: String? = null,
    @SerialName("capacity_weight_kg") val capacityWeightKg: String? = null,
    @SerialName("is_active") val isActive: Boolean? = null,
)

@Serializable
data class TransitAddressCreateRequest(
    @SerialName("address_line_1") val addressLine1: String,
    @SerialName("address_line_2") val addressLine2: String = "",
    val city: String,
    val state: String,
    @SerialName("postal_code") val postalCode: String,
    val country: String = "IN",
    val latitude: Double,
    val longitude: Double,
    @SerialName("geocoder_place_id") val geocoderPlaceId: String = "",
)

@Serializable
data class TransitAddressDto(
    val id: String,
    val city: String? = null,
    val state: String? = null,
)

@Serializable
data class TripCreateRequest(
    @SerialName("vehicle_id") val vehicleId: String,
    @SerialName("origin_id") val originId: String,
    @SerialName("destination_id") val destinationId: String,
    @SerialName("route_id") val routeId: String,
    @SerialName("departure_at") val departureAt: String,
    val eta: String,
    @SerialName("total_weight_kg") val totalWeightKg: String,
    @SerialName("price_per_kg") val pricePerKg: String,
    @SerialName("max_detour_km") val maxDetourKm: Int,
    @SerialName("allows_hazardous") val allowsHazardous: Boolean,
)

interface TransitApi {
    @GET(TransitPaths.VEHICLES)
    suspend fun vehicles(): Response<ResponseBody>

    @POST(TransitPaths.ADDRESSES)
    suspend fun createAddress(@Body body: TransitAddressCreateRequest): Response<TransitAddressDto>

    @POST(TransitPaths.TRIPS)
    suspend fun createTrip(
        @Header("Idempotency-Key") idempotencyKey: String,
        @Body body: TripCreateRequest,
    ): Response<ResponseBody>

    @GET(TransitPaths.CUSTOMER_TRIPS)
    suspend fun customerTrips(): Response<ResponseBody>

    /** Search saved addresses and backend-normalized Photon places. */
    @GET(TransitPaths.ADDRESS_SEARCH)
    suspend fun searchAddresses(@Query("q") query: String): Response<ResponseBody>

    @POST(TransitPaths.ORDER_ACCEPT)
    suspend fun acceptOrder(
        @Path("id") orderId: String,
        @Header("Idempotency-Key") idempotencyKey: String,
        @Body body: TripActionRequest,
    ): Response<ResponseBody>

    @POST(TransitPaths.ORDER_REJECT)
    suspend fun rejectOrder(
        @Path("id") orderId: String,
        @Header("Idempotency-Key") idempotencyKey: String,
        @Body body: TripActionRequest,
    ): Response<ResponseBody>

    @POST(TransitPaths.TRIP_CANCEL)
    suspend fun cancelTrip(
        @Path("id") tripId: String,
        @Header("Idempotency-Key") idempotencyKey: String,
        @Body body: TripActionRequest,
    ): Response<ResponseBody>

    /** Route suggestions from raw pin coordinates (no TransitAddress created). */
    @POST(TransitPaths.ROUTES_SUGGEST_BY_COORDINATES)
    suspend fun suggestRoutesByCoordinates(
        @Body body: RouteSuggestByCoordinatesRequest,
    ): Response<ResponseBody>

    /** Route suggestions from saved TransitAddress IDs. */
    @POST(TransitPaths.ROUTES_SUGGEST)
    suspend fun suggestRoutes(
        @Body body: RouteSuggestRequest,
    ): Response<ResponseBody>

    /** Poll an async route-suggestion job (`pending` / `ready` / `failed`). */
    @GET(TransitPaths.ROUTES_SUGGEST_STATUS)
    suspend fun routeSuggestionStatus(
        @Path("job_id") jobId: String,
    ): Response<ResponseBody>
}
