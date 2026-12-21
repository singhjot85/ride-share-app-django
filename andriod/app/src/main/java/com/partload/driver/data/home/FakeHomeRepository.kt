package com.partload.driver.data.home

import com.partload.driver.domain.DriverDetails
import com.partload.driver.domain.LoadOffer
import com.partload.driver.domain.Order
import com.partload.driver.domain.OrderStage
import com.partload.driver.domain.Place
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import java.time.LocalDate
import javax.inject.Inject
import javax.inject.Singleton

/**
 * DUMMY DATA. Replace each function body with a Retrofit call later;
 * the screens only talk to [HomeRepository], so nothing else changes.
 */
@Singleton
class FakeHomeRepository @Inject constructor() : HomeRepository {

    private val today = LocalDate.now()

    private val _orders = MutableStateFlow(seedOrders())
    override val orders: StateFlow<List<Order>> = _orders.asStateFlow()

    private val _details = MutableStateFlow<DriverDetails?>(
        DriverDetails(
            phone = "+91 98765 43210",
            licenseNumber = "PB10 2019 0045821",
            licenseExpiry = today.plusYears(4),
            experienceYears = 9,
            rating = 4.7f,
            totalTrips = 312,
            bloodGroup = "B+",
        )
    )
    override val driverDetails: StateFlow<DriverDetails?> = _details.asStateFlow()

    private var nextId = 100

    override suspend fun findLoads(source: Place, destination: Place): Result<List<LoadOffer>> {
        delay(2_800) // gives the truck animation time to play
        val km = 180 + ((source.city.length * 37 + destination.city.length * 53) % 900)
        val cargo = listOf(
            Triple("Packed groceries", 1200, 0),
            Triple("Cotton bales", 2400, 1),
            Triple("Steel pipes", 3800, 2),
            Triple("Furniture", 900, 1),
        )
        return Result.success(
            cargo.map { (name, kg, dayOffset) ->
                LoadOffer(
                    id = "L${nextId++}",
                    source = source,
                    destination = destination,
                    cargo = name,
                    weightKg = kg,
                    distanceKm = km,
                    fareRupees = (km * (14 + kg / 400)).let { (it / 50) * 50 },
                    pickupDate = today.plusDays(dayOffset.toLong()),
                )
            }
        )
    }

    override suspend fun acceptLoad(offer: LoadOffer): Result<Order> {
        delay(500)
        val hasCurrent = _orders.value.any { it.isCurrent }
        val order = Order(
            id = "ORD-${offer.id}",
            source = offer.source,
            destination = offer.destination,
            cargo = offer.cargo,
            weightKg = offer.weightKg,
            distanceKm = offer.distanceKm,
            fareRupees = offer.fareRupees,
            date = offer.pickupDate,
            stage = if (hasCurrent) OrderStage.UPCOMING else OrderStage.GOING_TO_PICKUP,
        )
        _orders.update { listOf(order) + it }
        return Result.success(order)
    }

    override suspend fun advanceOrder(orderId: String): Result<Unit> {
        delay(300)
        _orders.update { list ->
            val next = OrderStage.entries.getOrNull(
                (list.firstOrNull { it.id == orderId }?.stage?.ordinal ?: return@update list) + 1
            ) ?: return@update list
            val moved = list.map { if (it.id == orderId) it.copy(stage = next) else it }
            // When a trip finishes, the next upcoming order (if any) becomes current.
            if (next == OrderStage.DELIVERED && moved.none { it.isCurrent }) {
                val upcoming = moved.filter { it.isUpcoming }.minByOrNull { it.date }
                moved.map { if (it.id == upcoming?.id) it.copy(stage = OrderStage.GOING_TO_PICKUP) else it }
            } else moved
        }
        return Result.success(Unit)
    }

    private fun seedOrders(): List<Order> = listOf(
        Order("ORD-4821", Place("Ludhiana", "Punjab"), Place("Jaipur", "Rajasthan"),
            "Textile rolls", 2200, 640, 16800, today, OrderStage.ON_THE_WAY),
        Order("ORD-4830", Place("Amritsar", "Punjab"), Place("Delhi", "Delhi"),
            "Packed food", 1800, 450, 11200, today.plusDays(2), OrderStage.UPCOMING),
        Order("ORD-4835", Place("Jalandhar", "Punjab"), Place("Mumbai", "Maharashtra"),
            "Auto parts", 3100, 1520, 38500, today.plusDays(5), OrderStage.UPCOMING),
        Order("ORD-4790", Place("Ludhiana", "Punjab"), Place("Chandigarh", "Chandigarh"),
            "Bicycles", 1500, 105, 4800, today.minusDays(3), OrderStage.DELIVERED),
        Order("ORD-4762", Place("Patiala", "Punjab"), Place("Agra", "Uttar Pradesh"),
            "Rice bags", 2800, 520, 14300, today.minusDays(8), OrderStage.DELIVERED),
        Order("ORD-4711", Place("Ludhiana", "Punjab"), Place("Lucknow", "Uttar Pradesh"),
            "Hosiery", 1900, 830, 21900, today.minusDays(15), OrderStage.DELIVERED),
    )
}
