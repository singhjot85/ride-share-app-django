package com.partload.driver.ui.home

import android.util.Log
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.partload.driver.data.documents.DocumentRepository
import com.partload.driver.data.documents.VerificationStatus
import com.partload.driver.data.documents.driverDetailsFromDocuments
import com.partload.driver.data.documents.vehicleInfoFromDocuments
import com.partload.driver.data.documents.withDocuments
import com.partload.driver.data.repository.LocationRepository
import com.partload.driver.data.transit.BackendVehicle
import com.partload.driver.data.transit.PublishTripRequest
import com.partload.driver.data.transit.PublishedRideRepository
import com.partload.driver.data.transit.RouteSuggestionResult
import com.partload.driver.data.transit.TripException
import com.partload.driver.data.transit.TripFailure
import com.partload.driver.data.transit.TripRepository
import com.partload.driver.domain.AddressDraft
import com.partload.driver.domain.DriverDetails
import com.partload.driver.domain.DriverProfile
import com.partload.driver.domain.Order
import com.partload.driver.domain.Place
import com.partload.driver.domain.ProfileRepository
import com.partload.driver.domain.PublishedRide
import com.partload.driver.domain.RouteOption
import com.partload.driver.domain.VehicleInfo
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import java.time.LocalDateTime
import java.time.temporal.ChronoUnit
import javax.inject.Inject

private const val PENDING_POLL_MS = 15_000L
private const val PUBLISHED_RIDES_POLL_MS = 30_000L
private const val ROUTE_POLL_INTERVAL_MS = 1_000L
private const val ROUTE_POLL_TIMEOUT_MS = 15_000L
private const val MAX_ROUTE_JOB_RESTARTS = 1

enum class PublishPhase { IDLE, PUBLISHING, SUCCESS, ERROR }

enum class RideStep { ROUTE, SUMMARY, DETAILS }

private fun defaultDeparture(): LocalDateTime =
    LocalDateTime.now().plusDays(1).withHour(6).withMinute(0).withSecond(0).withNano(0)

data class HomeUiState(
    val verificationStatus: VerificationStatus? = null,
    val profile: DriverProfile = DriverProfile(firstName = "Driver", lastName = "", photoPath = null, isVerified = false),
    val vehicle: VehicleInfo? = null,
    val details: DriverDetails? = null,
    val orders: List<Order> = emptyList(),
    val ordersRefreshing: Boolean = false,
    val orderActionId: String? = null,
    val source: Place? = null,
    val destination: Place? = null,
    val vehicles: List<BackendVehicle> = emptyList(),
    val vehiclesLoading: Boolean = true,
    val selectedVehicleId: String? = null,
    val remainingLoadKg: String = "",
    val departureAt: LocalDateTime = defaultDeparture(),
    val etaDays: Int = 2,
    val etaHours: Int = 0,
    val etaMinutes: Int = 0,
    val pricePerKg: String = "",
    val maxDetourKm: String = "5",
    val allowsHazardous: Boolean = false,
    val publishPhase: PublishPhase = PublishPhase.IDLE,
    val publishedTripId: String? = null,
    val publishError: TripFailure? = null,
    val publishErrorMessage: String? = null,
    val rideStep: RideStep = RideStep.ROUTE,
    val editingTripId: String? = null,
    val publishedRides: List<PublishedRide> = emptyList(),
    val publishedRidesRefreshing: Boolean = false,
    val publishedRidesRefreshFailed: Boolean = false,
    val deletingTripId: String? = null,
    val publishedError: TripFailure? = null,
    val publishedErrorMessage: String? = null,
    val routeOptions: List<RouteOption> = emptyList(),
    val selectedRouteId: String? = null,
    val routeOptionsLoading: Boolean = false,
    val routeOptionsError: TripFailure? = null,
    val routeOptionsErrorMessage: String? = null,
) {
    /** Only an explicitly chosen route is selectable; none is auto-picked. */
    val selectedRouteOption: RouteOption?
        get() = routeOptions.firstOrNull { it.id == selectedRouteId }
    val isVerified: Boolean get() = verificationStatus == VerificationStatus.VERIFIED
    val canContinueRoute: Boolean
        get() = source != null && destination != null && source != destination
    val canContinueToDetails: Boolean
        get() = canContinueRoute && selectedRouteOption != null
    val etaAt: LocalDateTime get() = departureAt.plusDays(etaDays.toLong()).plusHours(etaHours.toLong()).plusMinutes(etaMinutes.toLong())
    val etaDurationMinutes: Long get() = etaDays * 1440L + etaHours * 60L + etaMinutes
    val selectedVehicle: BackendVehicle?
        get() = vehicles.firstOrNull { it.id == selectedVehicleId } ?: vehicles.firstOrNull()
    val loadKg: Double? get() = remainingLoadKg.toDoubleOrNull()
    val price: Double? get() = pricePerKg.toDoubleOrNull()
    val detourKm: Int? get() = maxDetourKm.toIntOrNull()
    val exceedsVehicleCapacity: Boolean
        get() = loadKg?.let { load -> selectedVehicle?.capacityKg?.let { load > it } } ?: false
    val canPublish: Boolean
        get() = isVerified &&
            publishPhase != PublishPhase.PUBLISHING &&
            source != null && destination != null && source != destination &&
            selectedVehicle != null &&
            selectedRouteOption != null &&
            (loadKg ?: 0.0) > 0.0 && !exceedsVehicleCapacity &&
            (price ?: 0.0) > 0.0 &&
            detourKm != null && detourKm!! >= 0 &&
            etaDurationMinutes > 0 &&
            departureAt.isAfter(LocalDateTime.now().minusMinutes(5))
}

private data class RideDraft(
    val source: Place? = null,
    val destination: Place? = null,
    val selectedVehicleId: String? = null,
    val remainingLoadKg: String = "",
    val departureAt: LocalDateTime = defaultDeparture(),
    val etaDays: Int = 2,
    val etaHours: Int = 0,
    val etaMinutes: Int = 0,
    val pricePerKg: String = "",
    val maxDetourKm: String = "5",
    val allowsHazardous: Boolean = false,
    val publishPhase: PublishPhase = PublishPhase.IDLE,
    val publishedTripId: String? = null,
    val publishError: TripFailure? = null,
    val publishErrorMessage: String? = null,
    val rideStep: RideStep = RideStep.ROUTE,
    val editingTripId: String? = null,
    val deletingTripId: String? = null,
    val publishedError: TripFailure? = null,
    val publishedErrorMessage: String? = null,
    val routeOptions: List<RouteOption> = emptyList(),
    val selectedRouteId: String? = null,
    val routeOptionsLoading: Boolean = false,
    val routeOptionsError: TripFailure? = null,
    val routeOptionsErrorMessage: String? = null,
) {
    fun clearedResult() = copy(publishPhase = PublishPhase.IDLE, publishedTripId = null, publishError = null, publishErrorMessage = null)
}

@HiltViewModel
class HomeViewModel @Inject constructor(
    private val documents: DocumentRepository,
    private val profiles: ProfileRepository,
    private val locations: LocationRepository,
    private val trips: TripRepository,
    private val publishedRideStore: PublishedRideRepository,
) : ViewModel() {

    private val draft = MutableStateFlow(RideDraft())
    private val _vehicles = MutableStateFlow<List<BackendVehicle>>(emptyList())
    private val _vehiclesLoading = MutableStateFlow(true)
    private val _allPlaces = MutableStateFlow<List<Place>>(emptyList())
    val allPlaces: StateFlow<List<Place>> = _allPlaces.asStateFlow()

    private val _publishedRidesRefreshing = MutableStateFlow(false)
    private val _publishedRidesRefreshFailed = MutableStateFlow(false)

    private val _driverOrders = MutableStateFlow<List<Order>>(emptyList())
    private val _orderActionId = MutableStateFlow<String?>(null)

    private val documentState = combine(documents.verificationStatus, documents.records) { status, records ->
        status to records
    }

    private val base = combine(
        documentState,
        profiles.profile,
        profiles.vehicle,
        _driverOrders,
        flowOf<DriverDetails?>(null),
    ) { (status, records), profile, vehicle, orders, details ->
        HomeUiState(
            verificationStatus = status,
            profile = profile ?: HomeUiState().profile,
            vehicle = vehicle?.withDocuments(records) ?: vehicleInfoFromDocuments(records),
            details = details?.withDocuments(records) ?: driverDetailsFromDocuments(records),
            orders = orders,
        )
    }

    private val rideState = combine(draft, _vehicles, _vehiclesLoading) { d, vehicles, loading ->
        Triple(d, vehicles, loading)
    }

    val state: StateFlow<HomeUiState> = combine(
        combine(base, rideState) { b, ride ->
            val (d, vehicles, loading) = ride
            b.copy(
                source = d.source,
                destination = d.destination,
                vehicles = vehicles,
                vehiclesLoading = loading,
                selectedVehicleId = d.selectedVehicleId,
                remainingLoadKg = d.remainingLoadKg,
                departureAt = d.departureAt,
                etaDays = d.etaDays,
                etaHours = d.etaHours,
                etaMinutes = d.etaMinutes,
                pricePerKg = d.pricePerKg,
                maxDetourKm = d.maxDetourKm,
                allowsHazardous = d.allowsHazardous,
                publishPhase = d.publishPhase,
                publishedTripId = d.publishedTripId,
                publishError = d.publishError,
                publishErrorMessage = d.publishErrorMessage,
                rideStep = d.rideStep,
                editingTripId = d.editingTripId,
                deletingTripId = d.deletingTripId,
                publishedError = d.publishedError,
                publishedErrorMessage = d.publishedErrorMessage,
                routeOptions = d.routeOptions,
                selectedRouteId = d.selectedRouteId,
                routeOptionsLoading = d.routeOptionsLoading,
                routeOptionsError = d.routeOptionsError,
                routeOptionsErrorMessage = d.routeOptionsErrorMessage,
            )
        },
        combine(
            combine(
                publishedRideStore.rides,
                _publishedRidesRefreshing,
                _publishedRidesRefreshFailed,
            ) { rides, refreshing, failed -> Triple(rides, refreshing, failed) },
            combine(
                _publishedRidesRefreshing,
                _orderActionId,
            ) { refreshing, actionId -> refreshing to actionId },
        ) { ridesMeta, ordersMeta ->
            val (rides, refreshing, failed) = ridesMeta
            val (ordersRefreshing, orderActionId) = ordersMeta
            ridesMeta.let { rides }
            Triple(rides, refreshing, failed) to (ordersRefreshing to orderActionId)
        },
    ) { merged, (ridesMeta, ordersMeta) ->
        val (rides, refreshing, failed) = ridesMeta
        val (ordersRefreshing, orderActionId) = ordersMeta
        merged.copy(
            publishedRides = rides,
            publishedRidesRefreshing = refreshing,
            publishedRidesRefreshFailed = failed,
            ordersRefreshing = ordersRefreshing,
            orderActionId = orderActionId,
        )
    }
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), HomeUiState())

    init {
        viewModelScope.launch { documents.refreshStatus() }
        viewModelScope.launch { loadVehicles() }
        viewModelScope.launch {
            while (true) {
                delay(PENDING_POLL_MS)
                if (state.value.verificationStatus == VerificationStatus.PENDING) {
                    documents.refreshStatus()
                }
            }
        }
        refreshPublishedRides(silent = true)
        viewModelScope.launch {
            while (true) {
                delay(PUBLISHED_RIDES_POLL_MS)
                refreshPublishedRides(silent = true)
            }
        }
    }

    /** Orders ride along with the rides snapshot (single polling request). */
    fun refreshDriverOrders(silent: Boolean = false) = refreshPublishedRides(silent)

    fun acceptOrder(orderId: String) = runOrderAction(orderId) { trips.acceptOrder(orderId) }

    fun rejectOrder(orderId: String) = runOrderAction(orderId) { trips.rejectOrder(orderId) }

    private fun runOrderAction(orderId: String, call: suspend () -> Result<Unit>) {
        if (_orderActionId.value != null) return
        _orderActionId.value = orderId
        viewModelScope.launch {
            call()
            _orderActionId.value = null
            refreshDriverOrders(silent = true)
        }
    }

    /**
     * Fetch the driver's snapshot from the backend in ONE request: trips
     * with each trip's orders nested inside (source of truth). Manual
     * refreshes surface failures; background polls keep the last known
     * data silently.
     */
    fun refreshPublishedRides(silent: Boolean = false) {
        if (_publishedRidesRefreshing.value) return
        _publishedRidesRefreshing.value = true
        viewModelScope.launch {
            trips.driverSnapshot()
                .onSuccess { snapshot ->
                    publishedRideStore.replaceAll(snapshot.rides)
                    _driverOrders.value = snapshot.orders
                    _publishedRidesRefreshFailed.value = false
                }
                .onFailure {
                    if (!silent) _publishedRidesRefreshFailed.value = true
                }
            _publishedRidesRefreshing.value = false
        }
    }

    private suspend fun loadVehicles() {
        _vehiclesLoading.value = true
        trips.vehicles()
            .onSuccess { list ->
                _vehicles.value = list
                draft.update {
                    if (it.selectedVehicleId == null) it.copy(selectedVehicleId = list.firstOrNull()?.id) else it
                }
            }
            .onFailure {
                _vehicles.value = emptyList()
            }
        _vehiclesLoading.value = false
    }

    /** Create a saved TransitAddress from edited confirmation fields. */
    suspend fun saveAddress(draft: AddressDraft): Result<Place> = locations.createAddress(draft)

    private var placeSearchJob: Job? = null

    /** API-backed place suggestions for the route picker (min. 2 chars). */
    fun searchPlaces(query: String) {
        placeSearchJob?.cancel()
        val q = query.trim()
        if (q.length < 2) {
            _allPlaces.value = emptyList()
            return
        }
        placeSearchJob = viewModelScope.launch {
            delay(250)
            _allPlaces.value = locations.search(q)
        }
    }

    private var routeJob: Job? = null

    fun setSource(place: Place) {
        draft.update { it.copy(source = place).clearedResult() }
        refreshRouteOptions()
    }

    fun setDestination(place: Place) {
        draft.update { it.copy(destination = place).clearedResult() }
        refreshRouteOptions()
    }

    fun swapPlaces() {
        draft.update { it.copy(source = it.destination, destination = it.source).clearedResult() }
        refreshRouteOptions()
    }

    fun selectRouteOption(id: String) {
        if (draft.value.routeOptions.any { it.id == id }) {
            draft.update {
                it.copy(
                    selectedRouteId = id,
                    publishPhase = if (it.publishPhase == PublishPhase.ERROR) PublishPhase.IDLE else it.publishPhase,
                    publishError = null,
                    publishErrorMessage = null,
                )
            }
        }
    }

    /** Re-request route suggestions after a failure/timeout or stale route. */
    fun retryRouteSuggestions() = refreshRouteOptions()

    /** Re-arm suggestions when returning to Home if a pending poll was cancelled. */
    fun ensureRouteSuggestions() {
        val d = draft.value
        if (d.source == null || d.destination == null || d.source == d.destination) return
        if (d.routeOptions.isNotEmpty() || d.routeOptionsLoading || d.selectedRouteId != null) return
        if (d.routeOptionsError != null) return
        refreshRouteOptions()
    }

    /** Stop any active route polling when leaving the Home screen. */
    fun onHomeScreenExit() {
        routeJob?.cancel()
        routeJob = null
        if (draft.value.routeOptionsLoading) {
            draft.update {
                it.copy(
                    routeOptions = emptyList(),
                    selectedRouteId = null,
                    routeOptionsLoading = false,
                )
            }
        }
    }

    private fun refreshRouteOptions(restartCount: Int = 0) {
        routeJob?.cancel()
        routeJob = null
        val origin = draft.value.source
        val destination = draft.value.destination
        if (origin == null || destination == null || origin == destination) {
            draft.update {
                it.copy(
                    routeOptions = emptyList(),
                    selectedRouteId = null,
                    routeOptionsLoading = false,
                    routeOptionsError = null,
                    routeOptionsErrorMessage = null,
                )
            }
            return
        }
        Log.d(TAG, "Requesting route suggestions: ${origin.label} -> ${destination.label}")
        draft.update {
            it.copy(
                routeOptions = emptyList(),
                selectedRouteId = null,
                routeOptionsLoading = true,
                routeOptionsError = null,
                routeOptionsErrorMessage = null,
            )
        }
        routeJob = viewModelScope.launch {
            val result = trips.routeSuggestions(origin, destination)
            if (!isCurrentRoute(origin, destination)) return@launch
            result
                .onSuccess { suggestion ->
                    when (suggestion) {
                        is RouteSuggestionResult.Ready -> applyRouteSuggestions(suggestion.routes)
                        is RouteSuggestionResult.Pending ->
                            pollRouteSuggestions(suggestion.jobId, origin, destination, restartCount)
                        is RouteSuggestionResult.Failed -> applyRouteFailure(TripFailure.Server, suggestion.detail)
                    }
                }
                .onFailure { e ->
                    val ex = e as? TripException
                    applyRouteFailure(ex?.failure ?: TripFailure.Server, ex?.backendMessage)
                }
        }
    }

    private fun isCurrentRoute(origin: Place, destination: Place): Boolean {
        val d = draft.value
        return d.source == origin && d.destination == destination
    }

    private suspend fun pollRouteSuggestions(
        jobId: String,
        origin: Place,
        destination: Place,
        restartCount: Int,
    ) {
        val deadline = System.currentTimeMillis() + ROUTE_POLL_TIMEOUT_MS
        while (true) {
            delay(ROUTE_POLL_INTERVAL_MS)
            if (!isCurrentRoute(origin, destination)) return
            if (System.currentTimeMillis() >= deadline) {
                applyRouteFailure(TripFailure.Timeout, null)
                return
            }
            val result = trips.routeSuggestionStatus(jobId)
            if (!isCurrentRoute(origin, destination)) return
            var finished = false
            result
                .onSuccess { status ->
                    when (status) {
                        is RouteSuggestionResult.Ready -> {
                            applyRouteSuggestions(status.routes)
                            finished = true
                        }
                        is RouteSuggestionResult.Pending -> Unit
                        is RouteSuggestionResult.Failed -> {
                            applyRouteFailure(TripFailure.Server, status.detail)
                            finished = true
                        }
                    }
                }
                .onFailure { e ->
                    val ex = e as? TripException
                    val failure = ex?.failure ?: TripFailure.Server
                    when (failure) {
                        // Job unknown/expired (404): re-request suggestions once.
                        TripFailure.RouteExpired -> {
                            if (restartCount < MAX_ROUTE_JOB_RESTARTS) {
                                refreshRouteOptions(restartCount + 1)
                            } else {
                                applyRouteFailure(failure, ex?.backendMessage)
                            }
                            finished = true
                        }
                        TripFailure.Unauthorized, TripFailure.NotDriver, TripFailure.InvalidTrip -> {
                            applyRouteFailure(failure, ex?.backendMessage)
                            finished = true
                        }
                        else -> {
                            applyRouteFailure(failure, ex?.backendMessage)
                            finished = true
                        }
                    }
                }
            if (finished) return
        }
    }

    private fun applyRouteSuggestions(routes: List<RouteOption>) {
        draft.update {
            it.copy(
                routeOptions = routes,
                selectedRouteId = null,
                routeOptionsLoading = false,
                routeOptionsError = null,
                routeOptionsErrorMessage = null,
            )
        }
    }

    private fun applyRouteFailure(failure: TripFailure, message: String?) {
        draft.update {
            it.copy(
                routeOptions = emptyList(),
                selectedRouteId = null,
                routeOptionsLoading = false,
                routeOptionsError = failure,
                routeOptionsErrorMessage = message?.takeIf { m -> m.isNotBlank() },
            )
        }
    }

    fun setVehicle(id: String) = draft.update { it.copy(selectedVehicleId = id) }
    fun setRemainingLoadKg(value: String) = draft.update { it.copy(remainingLoadKg = value.filterDecimal()) }
    fun setPricePerKg(value: String) = draft.update { it.copy(pricePerKg = value.filterDecimal()) }
    fun setMaxDetourKm(value: String) = draft.update { it.copy(maxDetourKm = value.filter { c -> c.isDigit() }.take(6)) }
    fun setDeparture(value: LocalDateTime) =
        draft.update { it.copy(departureAt = value.withSecond(0).withNano(0)).clearedResult() }
    fun setEta(days: Int, hours: Int, minutes: Int) = draft.update {
        it.copy(
            etaDays = days.coerceIn(0, 60),
            etaHours = hours.coerceIn(0, 23),
            etaMinutes = minutes.coerceIn(0, 59),
        ).clearedResult()
    }
    fun setAllowsHazardous(value: Boolean) = draft.update { it.copy(allowsHazardous = value) }
    fun dismissPublishResult() = draft.update { it.clearedResult() }

    fun nextToSummary() {
        if (!state.value.canContinueRoute) return
        draft.update { it.copy(rideStep = RideStep.SUMMARY) }
        // Ensure suggestions are requested before/when entering Review Route.
        // If the request already kicked off on destination pick and is still
        // in flight or already loaded, keep it; otherwise request now.
        val d = draft.value
        if (d.routeOptions.isEmpty() && !d.routeOptionsLoading) {
            refreshRouteOptions()
        }
    }

    fun backToRoute() = draft.update { it.copy(rideStep = RideStep.ROUTE) }

    fun nextToDetails() {
        if (state.value.canContinueToDetails) draft.update { it.copy(rideStep = RideStep.DETAILS) }
    }

    fun backToSummary() = draft.update { it.copy(rideStep = RideStep.SUMMARY) }

    fun startNewRide() {
        routeJob?.cancel()
        routeJob = null
        val vehicleId = draft.value.selectedVehicleId
        draft.value = RideDraft(selectedVehicleId = vehicleId)
    }

    fun editPublishedRide(ride: PublishedRide) {
        val totalMinutes = ChronoUnit.MINUTES.between(ride.departureAt, ride.etaAt).coerceAtLeast(0)
        val days = (totalMinutes / 1440).toInt()
        val hours = ((totalMinutes % 1440) / 60).toInt()
        val minutes = (totalMinutes % 60).toInt()
        draft.value = RideDraft(
            source = ride.source,
            destination = ride.destination,
            selectedVehicleId = ride.vehicleId,
            remainingLoadKg = ride.remainingLoadKg.formatInput(),
            departureAt = ride.departureAt,
            etaDays = days,
            etaHours = hours,
            etaMinutes = minutes,
            pricePerKg = ride.pricePerKg.formatInput(),
            maxDetourKm = ride.maxDetourKm.toString(),
            allowsHazardous = ride.allowsHazardous,
            rideStep = RideStep.ROUTE,
            editingTripId = ride.tripId,
        )
        refreshRouteOptions()
    }

    fun cancelEditing() {
        routeJob?.cancel()
        routeJob = null
        val vehicleId = draft.value.selectedVehicleId
        draft.value = RideDraft(selectedVehicleId = vehicleId)
    }

    fun deletePublishedRide(ride: PublishedRide) {
        if (draft.value.deletingTripId != null) return
        draft.update { it.copy(deletingTripId = ride.tripId, publishedError = null, publishedErrorMessage = null) }
        viewModelScope.launch {
            trips.cancel(ride.tripId)
                .onSuccess {
                    publishedRideStore.remove(ride.tripId)
                    draft.update { it.copy(deletingTripId = null) }
                }
                .onFailure { e ->
                    val ex = e as? TripException
                    draft.update {
                        it.copy(
                            deletingTripId = null,
                            publishedError = ex?.failure ?: TripFailure.Server,
                            publishedErrorMessage = ex?.backendMessage,
                        )
                    }
                }
        }
    }

    fun dismissPublishedError() = draft.update {
        it.copy(publishedError = null, publishedErrorMessage = null)
    }

    private fun Double.formatInput(): String =
        if (this % 1.0 == 0.0) toLong().toString() else toString()

    fun publishRide() {
        val s = state.value
        if (!s.canPublish) return
        val vehicle = s.selectedVehicle ?: return
        val origin = s.source ?: return
        val destination = s.destination ?: return
        val routeId = s.selectedRouteId ?: return
        draft.update {
            it.copy(publishPhase = PublishPhase.PUBLISHING, publishedTripId = null, publishError = null, publishErrorMessage = null)
        }
        viewModelScope.launch {
            val result = trips.publish(
                PublishTripRequest(
                    vehicleId = vehicle.id,
                    origin = origin,
                    destination = destination,
                    routeId = routeId,
                    departureAt = s.departureAt,
                    etaAt = s.etaAt,
                    totalWeightKg = s.loadKg ?: 0.0,
                    pricePerKg = s.price ?: 0.0,
                    maxDetourKm = s.detourKm ?: 5,
                    allowsHazardous = s.allowsHazardous,
                )
            )
            result.onSuccess { tripId ->
                refreshPublishedRides(silent = true)
                val ride = PublishedRide(
                    tripId = tripId,
                    source = origin,
                    destination = destination,
                    vehicleId = vehicle.id,
                    vehicleLabel = vehicle.label,
                    remainingLoadKg = s.loadKg ?: 0.0,
                    departureAt = s.departureAt,
                    etaAt = s.etaAt,
                    pricePerKg = s.price ?: 0.0,
                    maxDetourKm = s.detourKm ?: 5,
                    allowsHazardous = s.allowsHazardous,
                )
                val editingId = s.editingTripId
                if (editingId != null) {
                    publishedRideStore.replace(editingId, ride)
                    draft.update {
                        it.copy(
                            publishPhase = PublishPhase.SUCCESS,
                            publishedTripId = tripId,
                            editingTripId = null,
                        )
                    }
                    viewModelScope.launch { trips.cancel(editingId) }
                } else {
                    publishedRideStore.add(ride)
                    draft.update { it.copy(publishPhase = PublishPhase.SUCCESS, publishedTripId = tripId) }
                }
            }.onFailure { e ->
                val ex = e as? TripException
                val failure = ex?.failure ?: TripFailure.Server
                val routeStale = failure == TripFailure.RouteExpired || failure == TripFailure.RouteMismatch
                draft.update {
                    it.copy(
                        publishPhase = PublishPhase.ERROR,
                        publishError = failure,
                        publishErrorMessage = ex?.backendMessage,
                        rideStep = if (routeStale) RideStep.SUMMARY else it.rideStep,
                    )
                }
                // Stale/invalid selected route: drop it and re-fetch suggestions
                // so the driver can pick a fresh route and publish again.
                if (routeStale) {
                    refreshRouteOptions()
                }
            }
        }
    }

    private companion object {
        const val TAG = "HomeViewModel"
    }

    private fun String.filterDecimal(): String {
        val cleaned = filter { it.isDigit() || it == '.' }
        val dot = cleaned.indexOf('.')
        return if (dot >= 0) {
            cleaned.substring(0, dot + 1) + cleaned.substring(dot + 1).replace(".", "").take(2)
        } else {
            cleaned
        }.take(12)
    }
}
