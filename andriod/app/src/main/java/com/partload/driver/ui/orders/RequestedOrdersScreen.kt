package com.partload.driver.ui.orders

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
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.ArrowForward
import androidx.compose.material.icons.filled.Mail
import androidx.compose.material.icons.filled.Person
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.partload.driver.domain.Order
import com.partload.driver.ui.components.AppCard
import com.partload.driver.ui.components.PartLoadButton
import com.partload.driver.ui.i18n.LocalStrings
import com.partload.driver.util.formatRupees

/**
 * Requested-orders inbox (opened from the top-bar mail icon): every order
 * a shipper created on this driver's trips, waiting for Accept/Reject.
 */
@Composable
fun RequestedOrdersScreen(
    orders: List<Order>,
    refreshing: Boolean,
    actionInProgressId: String?,
    onRefresh: () -> Unit,
    onAccept: (String) -> Unit,
    onReject: (String) -> Unit,
    onBack: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val t = LocalStrings.current
    val cs = MaterialTheme.colorScheme

    Column(
        modifier = modifier.fillMaxSize().padding(horizontal = 16.dp, vertical = 8.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            IconButton(onClick = onBack) {
                Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = t.back)
            }
            Text(
                t.inbox,
                style = MaterialTheme.typography.headlineSmall,
                modifier = Modifier.weight(1f),
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
            if (refreshing) {
                CircularProgressIndicator(modifier = Modifier.size(22.dp), strokeWidth = 2.dp)
            } else {
                IconButton(onClick = onRefresh) {
                    Icon(Icons.Filled.Refresh, contentDescription = t.refresh, tint = cs.primary)
                }
            }
        }

        if (orders.isEmpty()) {
            Column(
                modifier = Modifier.fillMaxWidth().padding(top = 64.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                Icon(
                    Icons.Filled.Mail, null,
                    tint = cs.outline,
                    modifier = Modifier.size(56.dp),
                )
                Text(t.noRequestedOrders, style = MaterialTheme.typography.titleMedium, color = cs.secondary)
            }
        } else {
            Column(
                modifier = Modifier.fillMaxSize().verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                orders.forEach { order ->
                    RequestedOrderCard(
                        order = order,
                        busy = actionInProgressId == order.id,
                        buttonsEnabled = actionInProgressId == null,
                        onAccept = { onAccept(order.id) },
                        onReject = { onReject(order.id) },
                    )
                }
                Spacer(Modifier.height(16.dp))
            }
        }
    }
}

@Composable
private fun RequestedOrderCard(
    order: Order,
    busy: Boolean,
    buttonsEnabled: Boolean,
    onAccept: () -> Unit,
    onReject: () -> Unit,
) {
    val t = LocalStrings.current
    val cs = MaterialTheme.colorScheme
    AppCard {
        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    order.source.city,
                    style = MaterialTheme.typography.titleLarge,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                Spacer(Modifier.width(8.dp))
                Icon(Icons.AutoMirrored.Filled.ArrowForward, null, tint = cs.primary, modifier = Modifier.size(20.dp))
                Spacer(Modifier.width(8.dp))
                Text(
                    order.destination.city,
                    style = MaterialTheme.typography.titleLarge,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                Spacer(Modifier.weight(1f))
                Text(order.id.take(8), style = MaterialTheme.typography.labelSmall, color = cs.outline)
            }

            Text(
                "${order.cargo}  •  ${order.weightKg} ${t.kg}  •  ${formatRupees(order.fareRupees)}",
                style = MaterialTheme.typography.bodyMedium,
                color = cs.onSurface,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
            if (order.shipperName.isNotBlank() || order.recipientName.isNotBlank()) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Filled.Person, null, tint = cs.secondary, modifier = Modifier.size(16.dp))
                    Spacer(Modifier.width(6.dp))
                    Text(
                        listOf(order.shipperName, order.recipientName)
                            .filter { it.isNotBlank() }
                            .joinToString(" → "),
                        style = MaterialTheme.typography.bodySmall,
                        color = cs.secondary,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
            }

            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                OutlinedButton(
                    onClick = onReject,
                    enabled = buttonsEnabled,
                    modifier = Modifier.weight(1f),
                ) {
                    Text(t.reject, color = cs.error)
                }
                PartLoadButton(
                    onClick = onAccept,
                    enabled = buttonsEnabled,
                    modifier = Modifier.weight(1f),
                ) {
                    if (busy) {
                        CircularProgressIndicator(modifier = Modifier.size(18.dp), strokeWidth = 2.dp)
                    } else {
                        Text(t.accept)
                    }
                }
            }
        }
    }
}
