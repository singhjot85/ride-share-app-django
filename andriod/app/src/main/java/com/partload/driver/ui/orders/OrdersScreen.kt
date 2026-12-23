package com.partload.driver.ui.orders

import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.slideOutHorizontally
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowForward
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Inventory2
import androidx.compose.material.icons.filled.LocalShipping
import androidx.compose.material.icons.filled.Straighten
import androidx.compose.material.icons.filled.Scale
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.partload.driver.domain.Order
import com.partload.driver.domain.OrderStage
import com.partload.driver.ui.components.AppCard
import com.partload.driver.ui.components.PartLoadButton
import com.partload.driver.ui.components.PillTabs
import com.partload.driver.ui.components.TruckScene
import com.partload.driver.ui.components.TruckSceneMode
import com.partload.driver.ui.i18n.LocalStrings
import com.partload.driver.ui.i18n.Strings
import com.partload.driver.util.formatRupees
import com.partload.driver.util.friendlyDate
import com.partload.driver.util.shortDate

@Composable
fun OrdersScreen(
    orders: List<Order>,
    onFindLoads: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val t = LocalStrings.current
    var tab by rememberSaveable { mutableIntStateOf(1) } // 0 rejected, 1 accepted (default), 2 past

    fun isAccepted(o: Order): Boolean =
        if (o.status.isNotBlank()) o.status in setOf("accepted", "picked_up")
        else !o.isPast && o.stage != OrderStage.REQUESTED

    fun isRejected(o: Order): Boolean = o.status == "rejected" || o.stage == OrderStage.REJECTED

    fun isPast(o: Order): Boolean =
        if (o.status.isNotBlank()) o.status in setOf("delivered", "cancelled", "expired", "bounced")
        else o.isPast

    val accepted = orders.filter(::isAccepted).sortedBy { it.date }
    val rejected = orders.filter(::isRejected).sortedByDescending { it.date }
    val past = orders.filter(::isPast).sortedByDescending { it.date }

    Column(modifier = modifier.fillMaxSize().padding(horizontal = 16.dp)) {
        PillTabs(
            labels = listOf(t.rejected, t.accepted, t.past),
            selected = tab,
            onSelect = { tab = it },
            badges = listOf(rejected.size, accepted.size, past.size),
        )
        Spacer(Modifier.height(12.dp))

        AnimatedContent(
            targetState = tab,
            transitionSpec = {
                val dir = if (targetState > initialState) 1 else -1
                (fadeIn(tween(250)) + slideInHorizontally(tween(300)) { dir * it / 5 }) togetherWith
                    (fadeOut(tween(150)) + slideOutHorizontally(tween(300)) { -dir * it / 5 })
            },
            label = "ordersTab",
            modifier = Modifier.weight(1f),
        ) { page ->
            val list = when (page) { 0 -> rejected; 1 -> accepted; else -> past }
            if (list.isEmpty()) {
                EmptyOrders(
                    message = when (page) { 0 -> t.noPast; 1 -> t.noCurrent; else -> t.noPast },
                    showAction = page == 1,
                    onAction = onFindLoads,
                )
            } else {
                Column(
                    modifier = Modifier.fillMaxSize().verticalScroll(rememberScrollState()),
                    verticalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    list.forEach { order ->
                        when (page) {
                            0 -> RejectedOrderCard(order)
                            1 -> if (order.stage == OrderStage.ON_THE_WAY) {
                                CurrentOrderCard(order)
                            } else {
                                UpcomingOrderCard(order)
                            }
                            else -> PastOrderCard(order)
                        }
                    }
                    Spacer(Modifier.height(16.dp))
                }
            }
        }
    }
}

@Composable
private fun EmptyOrders(message: String, showAction: Boolean, onAction: () -> Unit) {
    val t = LocalStrings.current
    val cs = MaterialTheme.colorScheme
    Column(
        modifier = Modifier.fillMaxSize().padding(24.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center,
    ) {
        Box(
            modifier = Modifier.size(88.dp).background(cs.surfaceContainer, CircleShape),
            contentAlignment = Alignment.Center,
        ) { Icon(Icons.Filled.LocalShipping, null, tint = cs.outline, modifier = Modifier.size(40.dp)) }
        Spacer(Modifier.height(16.dp))
        Text(message, style = MaterialTheme.typography.titleMedium, color = cs.secondary)
        if (showAction) {
            Spacer(Modifier.height(16.dp))
            PartLoadButton(onClick = onAction) { Text(t.goFindLoads) }
        }
    }
}

// ───────────── Current order: animated truck + step tracker + big button ─────────────

@Composable
private fun CurrentOrderCard(order: Order) {
    val t = LocalStrings.current
    val cs = MaterialTheme.colorScheme
    val stage = order.stage

    AppCard {
        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
            TruckScene(
                mode = TruckSceneMode.Trip(
                    // TODO(backend): replace the 0.6f with live trip progress (0..1) from GPS.
                    progress = if (stage == OrderStage.ON_THE_WAY) 0.6f else 0f,
                    cargoOnBoard = stage == OrderStage.LOADING || stage == OrderStage.ON_THE_WAY,
                    delivered = stage == OrderStage.DELIVERED,
                    driving = stage == OrderStage.ON_THE_WAY,
                    pulseSource = stage == OrderStage.GOING_TO_PICKUP,
                ),
                sceneHeight = 150.dp,
            )
            RouteTitle(order)
            StageTracker(stage, t)
            OrderFacts(order, t)


        }
    }
}

@Composable
private fun RouteTitle(order: Order) {
    val cs = MaterialTheme.colorScheme
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text(
            order.source.city, style = MaterialTheme.typography.headlineSmall,
            maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f, fill = false),
        )
        Icon(
            Icons.AutoMirrored.Filled.ArrowForward, null, tint = cs.primary,
            modifier = Modifier.padding(horizontal = 8.dp).size(20.dp),
        )
        Text(
            order.destination.city, style = MaterialTheme.typography.headlineSmall,
            maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f, fill = false),
        )
    }
}

/** 4 steps: Go to pickup → Load cargo → On the way → Delivered. Line fills as the order moves on. */
@Composable
private fun StageTracker(stage: OrderStage, t: Strings) {
    val cs = MaterialTheme.colorScheme
    val labels = listOf(t.stage1, t.stage2, t.stage3, t.stage4)
    // Map OrderStage -> index of the step the driver is working on now.
    val active = when (stage) {
        OrderStage.REQUESTED, OrderStage.REJECTED -> -1
        OrderStage.UPCOMING -> -1
        OrderStage.GOING_TO_PICKUP -> 0
        OrderStage.LOADING -> 1
        OrderStage.ON_THE_WAY -> 2
        OrderStage.DELIVERED -> 4
    }
    val fill by animateFloatAsState(
        (active.coerceAtLeast(0)).coerceAtMost(3) / 3f, tween(800, easing = FastOutSlowInEasing), label = "stageLine",
    )
    Column {
        Box(modifier = Modifier.fillMaxWidth().height(24.dp), contentAlignment = Alignment.CenterStart) {
            Box(modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp)) {
                Box(Modifier.fillMaxWidth().height(4.dp).background(cs.outlineVariant, CircleShape))
                Box(Modifier.fillMaxWidth(fill).height(4.dp).background(cs.tertiary, CircleShape))
            }
            Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                labels.indices.forEach { i ->
                    val done = i < active
                    val now = i == active
                    val color by animateColorAsState(
                        when { done -> cs.tertiary; now -> cs.primary; else -> cs.surfaceContainerHighest },
                        tween(400), label = "stageDot",
                    )
                    Box(Modifier.size(24.dp).background(color, CircleShape), contentAlignment = Alignment.Center) {
                        if (done) Icon(Icons.Filled.Check, null, tint = cs.onTertiary, modifier = Modifier.size(14.dp))
                    }
                }
            }
        }
        Spacer(Modifier.height(6.dp))
        Row(modifier = Modifier.fillMaxWidth()) {
            labels.forEachIndexed { i, label ->
                Text(
                    label,
                    style = MaterialTheme.typography.labelSmall,
                    color = if (i <= active) cs.onSurface else cs.outline,
                    textAlign = androidx.compose.ui.text.style.TextAlign.Center,
                    modifier = Modifier.weight(1f),
                    maxLines = 2,
                )
            }
        }
    }
}

@Composable
private fun OrderFacts(order: Order, t: Strings) {
    val cs = MaterialTheme.colorScheme
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
        Fact(Icons.Filled.Inventory2, t.cargo, order.cargo, Modifier.weight(1.3f))
        Fact(Icons.Filled.Scale, t.weight, "${order.weightKg} ${t.kg}", Modifier.weight(1f))
        Fact(Icons.Filled.Straighten, t.distance, "${order.distanceKm} ${t.km}", Modifier.weight(1f))
    }
    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
        Text(t.fare, style = MaterialTheme.typography.labelMedium, color = cs.outline, modifier = Modifier.weight(1f))
        Text(formatRupees(order.fareRupees), style = MaterialTheme.typography.headlineSmall, color = cs.tertiary)
    }
}

@Composable
private fun Fact(icon: androidx.compose.ui.graphics.vector.ImageVector, label: String, value: String, modifier: Modifier) {
    val cs = MaterialTheme.colorScheme
    Column(
        modifier = modifier.background(cs.surfaceContainerLowest, MaterialTheme.shapes.medium).padding(10.dp),
    ) {
        Icon(icon, null, tint = cs.primary, modifier = Modifier.size(18.dp))
        Spacer(Modifier.height(4.dp))
        Text(label, style = MaterialTheme.typography.labelSmall, color = cs.outline)
        Text(value, style = MaterialTheme.typography.titleMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

@Composable
private fun RejectedOrderCard(order: Order) {
    val t = LocalStrings.current
    val cs = MaterialTheme.colorScheme
    AppCard {
        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            RouteTitle(order)
            Text(
                "${order.cargo}  •  ${order.weightKg} ${t.kg}  •  ${formatRupees(order.fareRupees)}",
                style = MaterialTheme.typography.bodyMedium,
                color = cs.secondary,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
            Text(t.rejected, style = MaterialTheme.typography.labelMedium, color = cs.error)
        }
    }
}

// ───────────── Upcoming / Past: simple summary cards ─────────────

@Composable
private fun UpcomingOrderCard(order: Order) {
    val t = LocalStrings.current
    val cs = MaterialTheme.colorScheme
    AppCard {
        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    "${t.startsOn}: ${friendlyDate(order.date, t)}",
                    style = MaterialTheme.typography.labelMedium, color = cs.primary,
                    modifier = Modifier.weight(1f),
                )
                Text(order.id, style = MaterialTheme.typography.labelSmall, color = cs.outline)
            }
            RouteTitle(order)
            Text(
                "${order.cargo}  •  ${order.weightKg} ${t.kg}  •  ${order.distanceKm} ${t.km}",
                style = MaterialTheme.typography.bodyMedium, color = cs.secondary,
            )
            Text(formatRupees(order.fareRupees), style = MaterialTheme.typography.headlineSmall, color = cs.tertiary)
        }
    }
}

@Composable
private fun PastOrderCard(order: Order) {
    val t = LocalStrings.current
    val cs = MaterialTheme.colorScheme
    AppCard {
        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Filled.CheckCircle, null, tint = cs.tertiary, modifier = Modifier.size(18.dp))
                Spacer(Modifier.width(6.dp))
                Text(
                    "${t.deliveredOn}: ${shortDate(order.date)}",
                    style = MaterialTheme.typography.labelMedium, color = cs.tertiary,
                    modifier = Modifier.weight(1f),
                )
                Text(order.id, style = MaterialTheme.typography.labelSmall, color = cs.outline)
            }
            RouteTitle(order)
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    "${order.cargo}  •  ${order.distanceKm} ${t.km}",
                    style = MaterialTheme.typography.bodyMedium, color = cs.secondary,
                    modifier = Modifier.weight(1f),
                )
                Text(formatRupees(order.fareRupees), style = MaterialTheme.typography.titleMedium)
            }
        }
    }
}
