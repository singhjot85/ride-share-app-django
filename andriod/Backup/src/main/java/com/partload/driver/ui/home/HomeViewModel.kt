package com.partload.driver.ui.home

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.partload.driver.data.documents.DocumentRepository
import com.partload.driver.data.documents.VerificationStatus
import com.partload.driver.data.documents.withDocuments
import com.partload.driver.data.home.HomeRepository
import com.partload.driver.data.repository.LocationRepository
import com.partload.driver.data.transit.BackendVehicle
import com.partload.driver.data.transit.PublishTripRequest
import com.partload.driver.data.transit.PublishedRideRepository
import com.partload.driver.data.transit.TripException
import com.partload.driver.data.transit.TripFailure
import com.partload.driver.data.transit.TripRepository
import com.partload.driver.domain.DriverDetails
import com.partload.driver.domain.DriverProfile
import com.partload.driver.domain.Place
import com.partload.driver.domain.ProfileRepository
import com.partload.driver.domain.PublishedRide
import com.partload.driver.domain.VehicleInfo
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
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

enum class PublishPhase { IDLE, PUBLISHING, SUCCESS, ERROR }

enum class RideStep { ROUTE, SUMMARY, DETAILS }

private fun defaultDeparture(): LocalDateTime =
    LocalDateTime.now().plusDays(1).withHour(6).withMinute(0).withSecond(0).withNano(0)

data class HomeUiState(
    val verificationStatus: VerificationStatus? = null,
    val profile: DriverProfile = DriverProfile(firstName = "Driver", lastName = "", photoPath = null, isVerified = false),
    val vehicle: VehicleInfo? = null,
    val details: DriverDetails? = null,
    val orders: List<com.partload.driver.domain.Order> = emptyList(),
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
    val deletingTripId: String? = null,
    val publishedError: TripFailure? = null,
    val publishedErrorMessage: String? = null,
) {
    val isVerified: Boolean get() = verificationStatus == VerificationStatus.VERIFIED
    val canContinueRoute: Boolean
        get() = source != null && destination != null && source != destination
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
) {
    fun clearedResult() = copy(publishPhase = PublishPhase.IDLE, publishedTripId = null, publishError = null, publishErrorMessage = null)
}

@HiltViewModel
class HomeViewModel @Inject constructor(
    private val documents: DocumentRepository,
    private val home: HomeRepository,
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

    private val documentState = combine(documents.verificationStatus, documents.records) { status, records ->
        status to records
    }

    private val base = combine(
        documentState,
        profiles.profile,
        profiles.vehicle,
        home.orders,
        home.driverDetails,
    ) { (status, records), profile, vehicle, orders, details ->
        HomeUiState(
            verificationStatus = status,
            profile = profile ?: HomeUiState().profile,
            vehicle = vehicle?.withDocuments(records),
            details = details?.withDocuments(records),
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
            )
        },
        publishedRideStore.rides,
    ) { merged, rides -> merged.copy(publishedRides = rides) }
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), HomeUiState())

    init {
        viewModelScope.launch { _allPlaces.value = locations.places() }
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

    fun setSource(place: Place) = draft.update { it.copy(source = place).clearedResult() }
    fun setDestination(place: Place) = draft.update { it.copy(destination = place).clearedResult() }
    fun swapPlaces() = draft.update { it.copy(source = it.destination, destination = it.source).clearedResult() }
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
        if (state.value.canContinueRoute) draft.update { it.copy(rideStep = RideStep.SUMMARY) }
    }

    fun backToRoute() = draft.update { it.copy(rideStep = RideStep.ROUTE) }

    fun nextToDetails() {
        if (state.value.canContinueRoute) draft.update { it.copy(rideStep = RideStep.DETAILS) }
    }

    fun backToSummary() = draft.update { it.copy(rideStep = RideStep.SUMMARY) }

    fun startNewRide() {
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
    }

    fun cancelEditing() {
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
        draft.update {
            it.copy(publishPhase = PublishPhase.PUBLISHING, publishedTripId = null, publishError = null, publishErrorMessage = null)
        }
        viewModelScope.launch {
            val result = trips.publish(
                PublishTripRequest(
                    vehicleId = vehicle.id,
                    origin = origin,
                    destination = destination,
                    departureAt = s.departureAt,
                    etaAt = s.etaAt,
                    totalWeightKg = s.loadKg ?: 0.0,
                    pricePerKg = s.price ?: 0.0,
                    maxDetourKm = s.detourKm ?: 5,
                    allowsHazardous = s.allowsHazardous,
                )
            )
            result.onSuccess { tripId ->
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
                draft.update {
                    it.copy(
                        publishPhase = PublishPhase.ERROR,
                        publishError = ex?.failure ?: TripFailure.Server,
                        publishErrorMessage = ex?.backendMessage,
                    )
                }
            }
        }
    }

    fun advanceOrder(orderId: String) {
        viewModelScope.launch { home.advanceOrder(orderId) }
    }

    fun debugSetStatus(status: VerificationStatus) = documents.debugSetStatus(status)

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
