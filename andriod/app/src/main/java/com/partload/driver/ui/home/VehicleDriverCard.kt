package com.partload.driver.ui.home

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.LocalShipping
import androidx.compose.material.icons.filled.Scale
import androidx.compose.material.icons.filled.Star
import androidx.compose.material.icons.filled.Timeline
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material.icons.filled.WorkHistory
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.partload.driver.domain.DriverDetails
import com.partload.driver.domain.DriverProfile
import com.partload.driver.domain.VehicleInfo
import com.partload.driver.ui.components.AppCard
import com.partload.driver.ui.components.DriverAvatar
import com.partload.driver.ui.components.VerificationStatusBadge
import com.partload.driver.ui.i18n.LocalStrings
import com.partload.driver.ui.i18n.Strings
import com.partload.driver.util.ExpiryState
import com.partload.driver.util.expiryState
import com.partload.driver.util.formatKg
import com.partload.driver.util.shortDate
import java.time.LocalDate

@Composable
fun NumberPlate(number: String, modifier: Modifier = Modifier) {
    Box(
        modifier = modifier
            .background(Color(0xFFFFD93B), RoundedCornerShape(6.dp))
            .padding(2.dp)
            .background(Color(0xFFFFD93B), RoundedCornerShape(5.dp)),
    ) {
        Text(
            text = number,
            color = Color(0xFF1A1A1A),
            style = MaterialTheme.typography.titleMedium.copy(fontWeight = FontWeight.Bold),
            modifier = Modifier.padding(horizontal = 12.dp, vertical = 5.dp),
            maxLines = 1, overflow = TextOverflow.Ellipsis,
        )
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun VehicleDriverCard(
    profile: DriverProfile,
    details: DriverDetails?,
    vehicle: VehicleInfo?,
    isVerified: Boolean = false,
    modifier: Modifier = Modifier,
) {
    val t = LocalStrings.current
    val cs = MaterialTheme.colorScheme
    // Collapse toggle: minimizing this card frees vertical space so the
    // route map below it gets more room on screen.
    var expanded by rememberSaveable { mutableStateOf(true) }
    val chevronAngle by animateFloatAsState(if (expanded) 180f else 0f, tween(300), label = "infoChevron")
    AppCard(modifier) {
        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
            Row(
                modifier = Modifier.clickable { expanded = !expanded },
                verticalAlignment = Alignment.CenterVertically,
            ) {
                DriverAvatar(profile.photoPath, profile.initials, size = 58.dp)
                Spacer(Modifier.width(14.dp))
                Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                    Text(t.yourself.uppercase(), style = MaterialTheme.typography.labelSmall, color = cs.primary)
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(
                            profile.fullName.ifBlank { "${profile.firstName} ${profile.lastName}".trim() },
                            style = MaterialTheme.typography.titleLarge,
                            maxLines = 1, overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.weight(1f),
                        )
                        Spacer(Modifier.width(6.dp))
                        VerificationStatusBadge(isVerified = isVerified)
                    }
                }
                IconButton(onClick = { expanded = !expanded }) {
                    Icon(
                        Icons.Filled.KeyboardArrowDown,
                        contentDescription = if (expanded) t.collapse else t.expand,
                        tint = cs.outline,
                        modifier = Modifier.rotate(chevronAngle),
                    )
                }
            }
            AnimatedVisibility(
                visible = expanded,
                enter = expandVertically(tween(300)) + fadeIn(tween(300)),
                exit = shrinkVertically(tween(300)) + fadeOut(tween(300)),
            ) {
                Column(verticalArrangement = Arrangement.spacedBy(14.dp)) {
            if (details != null) {
                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    if (details.rating > 0.0) {
                        DetailChip(Icons.Filled.Star, Color(0xFFFFC107), "${details.rating} ${t.rating}")
                    }
                    if (details.totalTrips > 0) {
                        DetailChip(Icons.Filled.Timeline, cs.primary, "${details.totalTrips} ${t.trips.lowercase()}")
                    }
                    if (details.experienceYears > 0) {
                        DetailChip(Icons.Filled.WorkHistory, cs.tertiary, "${details.experienceYears} ${t.years} ${t.experience.lowercase()}")
                    }
                }
            }
            HorizontalDivider(color = cs.outlineVariant.copy(alpha = 0.6f))
            if (vehicle != null) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Box(
                        modifier = Modifier
                            .size(52.dp)
                            .background(cs.primaryContainer.copy(alpha = 0.16f), RoundedCornerShape(14.dp)),
                        contentAlignment = Alignment.Center,
                    ) {
                        Icon(Icons.Filled.LocalShipping, null, tint = cs.primary, modifier = Modifier.size(28.dp))
                    }
                    Spacer(Modifier.width(14.dp))
                    Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                        Text(t.yourVehicle.uppercase(), style = MaterialTheme.typography.labelSmall, color = cs.primary)
                        Text(
                            vehicle.type.ifBlank { t.vehicleType },
                            style = MaterialTheme.typography.titleMedium,
                            maxLines = 1, overflow = TextOverflow.Ellipsis,
                        )
                        if (vehicle.capacityKg > 0) {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Icon(Icons.Filled.Scale, null, tint = cs.secondary, modifier = Modifier.size(15.dp))
                                Spacer(Modifier.width(5.dp))
                                Text(
                                    "${t.capacity} ${formatKg(vehicle.capacityKg.toDouble())} ${t.kg}",
                                    style = MaterialTheme.typography.bodySmall, color = cs.secondary,
                                )
                            }
                        }
                    }
                    NumberPlate(vehicle.number)
                }
                DocumentValidityRows(vehicle, t)
                val expired = vehicle.documentDates(t).filter { (_, date) ->
                    date != null && expiryState(date) == ExpiryState.EXPIRED
                }
                if (expired.isNotEmpty()) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .background(cs.error.copy(alpha = 0.12f), RoundedCornerShape(10.dp))
                            .padding(12.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Icon(Icons.Filled.Warning, null, tint = cs.error, modifier = Modifier.size(20.dp))
                        Spacer(Modifier.width(10.dp))
                        Text(
                            expired.joinToString(", ") { (name, _) -> "$name ${t.expired.lowercase()}" },
                            style = MaterialTheme.typography.bodySmall, color = cs.error,
                        )
                    }
                }
            } else {
                Text(t.notAdded, style = MaterialTheme.typography.bodyMedium, color = cs.secondary)
            }
                }
            }
        }
    }
}

@Composable
private fun DetailChip(icon: ImageVector, tint: Color, text: String) {
    val cs = MaterialTheme.colorScheme
    Row(
        modifier = Modifier
            .background(cs.surfaceContainerLowest, RoundedCornerShape(50))
            .padding(horizontal = 12.dp, vertical = 7.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(icon, null, tint = tint, modifier = Modifier.size(16.dp))
        Spacer(Modifier.width(6.dp))
        Text(text, style = MaterialTheme.typography.labelMedium, color = cs.onSurface)
    }
}

@Composable
private fun DocumentValidityRows(vehicle: VehicleInfo, t: Strings) {
    val cs = MaterialTheme.colorScheme
    val rows = listOf(
        t.rc to vehicle.rcExpiry,
        t.puc to vehicle.pucExpiry,
        t.insurance to vehicle.insuranceExpiry,
    )
    Column(verticalArrangement = Arrangement.spacedBy(7.dp)) {
        Text(t.documentExpiry.uppercase(), style = MaterialTheme.typography.labelSmall, color = cs.outline)
        rows.forEach { (label, date) ->
            val state = date?.let { expiryState(it) }
            val dot = when (state) {
                ExpiryState.EXPIRED -> cs.error
                ExpiryState.SOON -> Color(0xFFE0A100)
                ExpiryState.VALID -> cs.tertiary
                null -> cs.outline
            }
            Row(modifier = Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Box(modifier = Modifier.size(8.dp).background(dot, CircleShape))
                Spacer(Modifier.width(10.dp))
                Text(label, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text(
                    date?.let { shortDate(it) } ?: t.notAdded,
                    style = MaterialTheme.typography.bodySmall, color = cs.secondary,
                )
                Spacer(Modifier.width(8.dp))
                Text(
                    when (state) {
                        ExpiryState.EXPIRED -> t.expired
                        ExpiryState.SOON -> t.expiresSoon
                        ExpiryState.VALID -> t.valid
                        null -> t.notAdded
                    },
                    style = MaterialTheme.typography.labelSmall,
                    color = dot,
                )
            }
        }
    }
}

fun VehicleInfo.documentDates(t: Strings) = listOf(
    t.rc to rcExpiry,
    t.puc to pucExpiry,
    t.insurance to insuranceExpiry,
    t.fitness to fitnessExpiry,
    t.permit to permitExpiry,
)
