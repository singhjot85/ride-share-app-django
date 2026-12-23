package com.partload.driver.data.home

import com.partload.driver.domain.DriverDetails
import com.partload.driver.domain.LoadOffer
import com.partload.driver.domain.Order
import com.partload.driver.domain.Place
import kotlinx.coroutines.flow.StateFlow

/** Everything the Home / Orders / Info screens need. Swap the fake for Retrofit later. */
interface HomeRepository {
    val orders: StateFlow<List<Order>>
    val driverDetails: StateFlow<DriverDetails?>

    /** Loads matching a route. */
    suspend fun findLoads(source: Place, destination: Place): Result<List<LoadOffer>>

    /** Driver accepted a load. It becomes an upcoming order (or the current one if none is running). */
    suspend fun acceptLoad(offer: LoadOffer): Result<Order>

    /** Driver taps the big button: move the order to its next stage. */
    suspend fun advanceOrder(orderId: String): Result<Unit>
}
