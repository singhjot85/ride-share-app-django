package com.partload.driver.ui.home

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
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowForward
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.Error
import androidx.compose.material.icons.filled.LocalShipping
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Route
import androidx.compose.material.icons.filled.SafetyCheck
import androidx.compose.material.icons.filled.TripOrigin
import androidx.compose.material.icons.filled.Visibility
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.partload.driver.data.transit.TripFailure
import com.partload.driver.domain.PublishedRide
import com.partload.driver.ui.components.AppCard
import com.partload.driver.ui.components.PartLoadButton
import com.partload.driver.ui.components.PillTabs
import com.partload.driver.ui.components.StatusChip
import com.partload.driver.ui.i18n.LocalStrings
import com.partload.driver.ui.i18n.Strings
import com.partload.driver.util.formatKg
import com.partload.driver.util.rideDateTime

@Composable
fun PublishedRidesScreen(
    rides: List<PublishedRide>,
    deletingTripId: String?,
    error: TripFailure?,
    errorMessage: String?,
    onDelete: (PublishedRide) -> Unit,
    onPublishNew: () -> Unit,
    onDismissError: () -> Unit,
    refreshFailed: Boolean = false,
    modifier: Modifier = Modifier,
) {
    val t = LocalStrings.current
    val cs = MaterialTheme.colorScheme
    var reviewTripId by rememberSaveable { mutableStateOf<String?>(null) }
    var deleteTripId by rememberSaveable { mutableStateOf<String?>(null) }
    val reviewRide = rides.firstOrNull { it.tripId == reviewTripId }
    val deleteRide = rides.firstOrNull { it.tripId == deleteTripId }

    var tab by rememberSaveable { mutableIntStateOf(1) } // 0 cancelled, 1 current (default), 2 past
    val cancelledRides = rides.filter { it.status == "cancelled" }
    val currentRides = rides.filter { it.status == "open" || it.status == "in_transit" || it.status.isBlank() }
    val pastRides = rides.filter { it.status == "completed" }
    val tabRides = when (tab) { 0 -> cancelledRides; 1 -> currentRides; else -> pastRides }

    Column(
        modifier = modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 16.dp, vertical = 8.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        PillTabs(
            labels = listOf(t.cancelledTrips, t.currentTrips, t.pastTrips),
            selected = tab,
            onSelect = { tab = it },
            badges = listOf(cancelledRides.size, currentRides.size, pastRides.size),
        )

        if (refreshFailed) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .background(cs.error.copy(alpha = 0.12f), RoundedCornerShape(14.dp))
                    .padding(14.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(Icons.Filled.Error, null, tint = cs.error, modifier = Modifier.size(24.dp))
                Spacer(Modifier.width(10.dp))
                Text(
                    t.errNetworkPublish,
                    style = MaterialTheme.typography.bodyMedium,
                    modifier = Modifier.weight(1f),
                )
            }
        }

        if (error != null) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .background(cs.error.copy(alpha = 0.12f), RoundedCornerShape(14.dp))
                    .padding(14.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(Icons.Filled.Error, null, tint = cs.error, modifier = Modifier.size(24.dp))
                Spacer(Modifier.width(10.dp))
                Text(
                    publishedErrorText(error, errorMessage, t),
                    style = MaterialTheme.typography.bodyMedium,
                    modifier = Modifier.weight(1f),
                )
                IconButton(onClick = onDismissError) {
                    Icon(Icons.Filled.Close, contentDescription = t.closeResults, tint = cs.error)
                }
            }
        }

        if (tabRides.isEmpty()) {
            Column(
                modifier = Modifier.fillMaxWidth().padding(top = 48.dp, bottom = 24.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                Box(
                    modifier = Modifier.size(92.dp).background(cs.surfaceContainer, CircleShape),
                    contentAlignment = Alignment.Center,
                ) {
                    Icon(Icons.Filled.Route, null, tint = cs.outline, modifier = Modifier.size(44.dp))
                }
                Text(
                    if (rides.isEmpty()) t.noPublishedRides
                    else when (tab) { 0 -> t.cancelledTrips; 1 -> t.currentTrips; else -> t.pastTrips },
                    style = MaterialTheme.typography.titleLarge, color = cs.onSurface,
                )
                if (rides.isEmpty()) {
                    Text(t.noPublishedRidesHint, style = MaterialTheme.typography.bodyMedium, color = cs.secondary)
                }
                Spacer(Modifier.height(4.dp))
                if (rides.isEmpty()) {
                    PartLoadButton(onClick = onPublishNew) { Text(t.publishRide) }
                }
            }
        } else {
            tabRides.forEach { ride ->
                PublishedRideCard(
                    ride = ride,
                    deleting = ride.tripId == deletingTripId,
                    onReview = { reviewTripId = ride.tripId },
                    onDelete = { deleteTripId = ride.tripId },
                )
            }
        }
        Spacer(Modifier.height(16.dp))
    }

    if (reviewRide != null) {
        RideReviewSheet(
            ride = reviewRide,
            onDismiss = { reviewTripId = null },
            onDelete = {
                reviewTripId = null
                deleteTripId = reviewRide.tripId
            },
        )
    }

    if (deleteRide != null) {
        AlertDialog(
            onDismissRequest = { deleteTripId = null },
            title = { Text(t.deleteRideTitle) },
            text = {
                Text("${t.deleteRideMsg}\n\n${deleteRide.source.city} → ${deleteRide.destination.city}")
            },
            confirmButton = {
                TextButton(onClick = {
                    deleteTripId = null
                    onDelete(deleteRide)
                }) { Text(t.deleteRide, color = cs.error) }
            },
            dismissButton = {
                TextButton(onClick = { deleteTripId = null }) { Text(t.cancel) }
            },
        )
    }
}

@Composable
private fun PublishedRideCard(
    ride: PublishedRide,
    deleting: Boolean,
    onReview: () -> Unit,
    onDelete: () -> Unit,
) {
    val t = LocalStrings.current
    val cs = MaterialTheme.colorScheme
    AppCard {
        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                val (chipText, chipColor) = when (ride.status.lowercase()) {
                    "in_transit" -> t.inTransit.uppercase() to cs.primary
                    "completed" -> t.completed.uppercase() to cs.secondary
                    "cancelled" -> t.cancelled.uppercase() to cs.error
                    else -> t.statusOpen.uppercase() to cs.tertiary
                }
                StatusChip(chipText, chipColor)
                Spacer(Modifier.width(8.dp))
                Text(
                    "${t.tripId}: ${ride.tripId.take(8)}…",
                    style = MaterialTheme.typography.labelSmall, color = cs.outline,
                    modifier = Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis,
                )
            }
            RouteRow(ride)
            HorizontalDivider(color = cs.outlineVariant.copy(alpha = 0.6f))
            DetailRow(t.departureLabel, rideDateTime(ride.departureAt))
            DetailRow(t.etaLabel, "${t.arrives} ${rideDateTime(ride.etaAt)}")
            DetailRow(t.remainingLoad, "${formatKg(ride.remainingLoadKg)} ${t.kg}")
            DetailRow(t.proposedPrice, "₹${trimNumber(ride.pricePerKg)} /${t.kg}")
            DetailRow(t.maxDetour, "${ride.maxDetourKm} ${t.km}")
            DetailRow(t.allowHazardous, if (ride.allowsHazardous) t.yes else t.no)
            DetailRow(t.vehicleLabel, ride.vehicleLabel.ifBlank { t.noVehicle })
            if (deleting) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    CircularProgressIndicator(modifier = Modifier.size(18.dp), strokeWidth = 2.dp)
                    Spacer(Modifier.width(8.dp))
                    Text(t.deleteRide, style = MaterialTheme.typography.bodyMedium, color = cs.secondary)
                }
            } else {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton(onClick = onReview, modifier = Modifier.weight(1f)) {
                        Icon(Icons.Filled.Visibility, null, modifier = Modifier.size(18.dp))
                        Spacer(Modifier.width(6.dp))
                        Text(t.reviewRide)
                    }
                    IconButton(
                        onClick = onDelete,
                        modifier = Modifier
                            .size(48.dp)
                            .background(cs.error.copy(alpha = 0.14f), CircleShape),
                    ) {
                        Icon(Icons.Filled.Delete, contentDescription = t.deleteRide, tint = cs.error, modifier = Modifier.size(22.dp))
                    }
                }
            }
        }
    }
}

@Composable
private fun RouteRow(ride: PublishedRide) {
    val cs = MaterialTheme.colorScheme
    Row(verticalAlignment = Alignment.CenterVertically) {
        Column(modifier = Modifier.weight(1f)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Filled.TripOrigin, null, tint = cs.primary, modifier = Modifier.size(18.dp))
                Spacer(Modifier.width(7.dp))
                Text(ride.source.city, style = MaterialTheme.typography.titleMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            Text(
                ride.source.state, style = MaterialTheme.typography.bodySmall, color = cs.secondary,
                modifier = Modifier.padding(start = 25.dp),
            )
        }
        Icon(Icons.AutoMirrored.Filled.ArrowForward, null, tint = cs.primary, modifier = Modifier.size(20.dp))
        Column(modifier = Modifier.weight(1f)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Filled.LocalShipping, null, tint = cs.tertiary, modifier = Modifier.size(18.dp))
                Spacer(Modifier.width(7.dp))
                Text(ride.destination.city, style = MaterialTheme.typography.titleMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            Text(
                ride.destination.state, style = MaterialTheme.typography.bodySmall, color = cs.secondary,
                modifier = Modifier.padding(start = 25.dp),
            )
        }
    }
}

@Composable
private fun DetailRow(label: String, value: String) {
    val cs = MaterialTheme.colorScheme
    Row(modifier = Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Text(
            label.uppercase(), style = MaterialTheme.typography.labelSmall, color = cs.outline,
            modifier = Modifier.width(118.dp),
        )
        Text(value, style = MaterialTheme.typography.titleSmall, modifier = Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun RideReviewSheet(
    ride: PublishedRide,
    onDismiss: () -> Unit,
    onDelete: () -> Unit,
) {
    val t = LocalStrings.current
    val cs = MaterialTheme.colorScheme
    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
        containerColor = cs.surfaceContainerLow,
    ) {
        Column(
            modifier = Modifier.fillMaxWidth().padding(horizontal = 20.dp, vertical = 8.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(t.reviewRide, style = MaterialTheme.typography.headlineSmall, modifier = Modifier.weight(1f))
                StatusChip(t.statusOpen.uppercase(), cs.tertiary)
            }
            RouteRow(ride)
            HorizontalDivider(color = cs.outlineVariant.copy(alpha = 0.6f))
            ReviewRow(Icons.Filled.LocalShipping, t.vehicleLabel, ride.vehicleLabel.ifBlank { t.noVehicle })
            ReviewRow(Icons.Filled.TripOrigin, t.departureLabel, rideDateTime(ride.departureAt))
            ReviewRow(Icons.Filled.SafetyCheck, t.etaLabel, "${t.arrives} ${rideDateTime(ride.etaAt)}")
            ReviewRow(Icons.Filled.LocalShipping, t.remainingLoad, "${formatKg(ride.remainingLoadKg)} ${t.kg}")
            ReviewRow(Icons.Filled.LocalShipping, t.proposedPrice, "₹${trimNumber(ride.pricePerKg)} /${t.kg}")
            ReviewRow(Icons.Filled.Route, t.maxDetour, "${ride.maxDetourKm} ${t.km}")
            ReviewRow(
                if (ride.allowsHazardous) Icons.Filled.Warning else Icons.Filled.CheckCircle,
                t.allowHazardous,
                if (ride.allowsHazardous) t.yes else t.no,
            )
            Text("${t.tripId}: ${ride.tripId}", style = MaterialTheme.typography.bodySmall, color = cs.outline)
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                OutlinedButton(onClick = onDelete, modifier = Modifier.weight(1f)) {
                    Icon(Icons.Filled.Delete, null, tint = cs.error, modifier = Modifier.size(18.dp))
                    Spacer(Modifier.width(6.dp))
                    Text(t.deleteRide, color = cs.error)
                }
            }
            TextButton(onClick = onDismiss, modifier = Modifier.align(Alignment.CenterHorizontally)) {
                Text(t.closeResults)
            }
            Spacer(Modifier.height(12.dp))
        }
    }
}

@Composable
private fun ReviewRow(icon: ImageVector, label: String, value: String) {
    val cs = MaterialTheme.colorScheme
    Row(modifier = Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Icon(icon, null, tint = cs.primary, modifier = Modifier.size(20.dp))
        Spacer(Modifier.width(12.dp))
        Column(modifier = Modifier.weight(1f)) {
            Text(label.uppercase(), style = MaterialTheme.typography.labelSmall, color = cs.outline)
            Text(value, style = MaterialTheme.typography.titleSmall)
        }
    }
}

private fun trimNumber(value: Double): String =
    if (value % 1.0 == 0.0) value.toLong().toString() else value.toString()

private fun publishedErrorText(error: TripFailure, backend: String?, t: Strings): String = when (error) {
    TripFailure.Unauthorized -> t.errSessionExpired
    TripFailure.Network -> t.errNetworkPublish
    TripFailure.NotDriver -> t.errNotDriver
    TripFailure.InvalidTrip, TripFailure.AddressFailed ->
        backend?.takeIf { it.contains(' ') } ?: t.errDeleteRide
    else -> backend?.takeIf { it.contains(' ') } ?: t.errDeleteRide
}
