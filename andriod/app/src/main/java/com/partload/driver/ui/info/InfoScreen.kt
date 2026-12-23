package com.partload.driver.ui.info

import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.slideOutHorizontally
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Badge
import androidx.compose.material.icons.filled.Bloodtype
import androidx.compose.material.icons.filled.CalendarMonth
import androidx.compose.material.icons.filled.Call
import androidx.compose.material.icons.filled.LocalShipping
import androidx.compose.material.icons.filled.Star
import androidx.compose.material.icons.filled.Timeline
import androidx.compose.material.icons.filled.WorkHistory
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import com.partload.driver.domain.DriverDetails
import com.partload.driver.domain.DriverProfile
import com.partload.driver.domain.VehicleInfo
import com.partload.driver.ui.components.AppCard
import com.partload.driver.ui.components.DriverAvatar
import com.partload.driver.ui.components.InfoRow
import com.partload.driver.ui.components.PillTabs
import com.partload.driver.ui.components.StatusChip
import com.partload.driver.ui.components.VerificationStatusBadge
import com.partload.driver.ui.home.NumberPlate
import com.partload.driver.ui.home.documentDates
import com.partload.driver.ui.i18n.LocalStrings
import com.partload.driver.ui.i18n.Strings
import com.partload.driver.util.ExpiryState
import com.partload.driver.util.expiryState
import com.partload.driver.util.fullDate
import java.time.LocalDate

@Composable
fun InfoScreen(
    profile: DriverProfile,
    isVerified: Boolean,
    details: DriverDetails?,
    vehicle: VehicleInfo?,
    modifier: Modifier = Modifier,
) {
    val t = LocalStrings.current
    var tab by rememberSaveable { mutableIntStateOf(0) }

    Column(modifier = modifier.fillMaxSize().padding(horizontal = 16.dp)) {
        PillTabs(listOf(t.driverInfo, t.vehicleInfo), tab, onSelect = { tab = it })
        Spacer(Modifier.height(12.dp))
        AnimatedContent(
            targetState = tab,
            transitionSpec = {
                val dir = if (targetState > initialState) 1 else -1
                (fadeIn(tween(250)) + slideInHorizontally(tween(300)) { dir * it / 5 }) togetherWith
                    (fadeOut(tween(150)) + slideOutHorizontally(tween(300)) { -dir * it / 5 })
            },
            label = "infoTab",
            modifier = Modifier.weight(1f),
        ) { page ->
            Column(
                modifier = Modifier.fillMaxSize().verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                if (page == 0) DriverInfo(profile, isVerified, details, t) else VehicleInfoView(vehicle, t)
                Spacer(Modifier.height(16.dp))
            }
        }
    }
}

@Composable
private fun DriverInfo(profile: DriverProfile, isVerified: Boolean, details: DriverDetails?, t: Strings) {
    val cs = MaterialTheme.colorScheme
    AppCard {
        Column(
            modifier = Modifier.padding(20.dp).fillMaxWidth(),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            DriverAvatar(profile.photoPath, profile.initials, size = 88.dp)
            Text(profile.fullName, style = MaterialTheme.typography.headlineMedium)
            VerificationStatusBadge(isVerified = isVerified)
        }
    }
    if (details == null) return
    AppCard {
        Column(modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) {
            if (details.phone.isNotBlank()) {
                InfoRow(t.phone, details.phone, icon = Icons.Filled.Call)
                Divider()
            }
            if (details.licenseNumber.isNotBlank()) {
                InfoRow(t.licenseNo, details.licenseNumber, icon = Icons.Filled.Badge)
                Divider()
            }
            InfoRow(
                t.licenseValidTill, fullDate(details.licenseExpiry), icon = Icons.Filled.CalendarMonth,
                trailing = { ExpiryChip(details.licenseExpiry, t) },
            )
            if (details.experienceYears > 0) {
                Divider()
                InfoRow(t.experience, "${details.experienceYears} ${t.years}", icon = Icons.Filled.WorkHistory)
            }
            if (details.rating > 0.0) {
                Divider()
                InfoRow(t.rating, "${details.rating} / 5", icon = Icons.Filled.Star)
            }
            if (details.totalTrips > 0) {
                Divider()
                InfoRow(t.trips, details.totalTrips.toString(), icon = Icons.Filled.Timeline)
            }
            if (details.bloodGroup.isNotBlank()) {
                Divider()
                InfoRow(t.bloodGroup, details.bloodGroup, icon = Icons.Filled.Bloodtype)
            }
        }
    }
}

@Composable
private fun VehicleInfoView(vehicle: VehicleInfo?, t: Strings) {
    val cs = MaterialTheme.colorScheme
    if (vehicle == null) {
        Text(t.notAdded, style = MaterialTheme.typography.bodyLarge, color = cs.outline)
        return
    }
    AppCard {
        Column(
            modifier = Modifier.padding(20.dp).fillMaxWidth(),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            androidx.compose.material3.Icon(Icons.Filled.LocalShipping, null, tint = cs.primary, modifier = Modifier.size(40.dp))
            NumberPlate(vehicle.number)
            if (vehicle.type.isNotBlank()) {
                Text(vehicle.type, style = MaterialTheme.typography.headlineSmall)
            }
            if (vehicle.capacityKg > 0) {
                Text("${t.capacity}: ${vehicle.capacityKg} ${t.kg}", style = MaterialTheme.typography.bodyMedium, color = cs.secondary)
            }
        }
    }
    Text(t.documentExpiry, style = MaterialTheme.typography.headlineSmall, modifier = Modifier.padding(top = 4.dp))
    AppCard {
        Column(modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) {
            val docs = vehicle.documentDates(t)
            docs.forEachIndexed { index, (name, date) ->
                InfoRow(
                    label = name,
                    value = date?.let { fullDate(it) } ?: t.notAdded,
                    trailing = { if (date != null) ExpiryChip(date, t) },
                )
                if (index != docs.lastIndex) Divider()
            }
        }
    }
}

@Composable
private fun Divider() = HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.5f))

@Composable
private fun ExpiryChip(date: LocalDate, t: Strings) {
    val cs = MaterialTheme.colorScheme
    when (expiryState(date)) {
        ExpiryState.EXPIRED -> StatusChip(t.expired, cs.error)
        ExpiryState.SOON -> StatusChip(t.expiresSoon, Color(0xFFE0A100))
        ExpiryState.VALID -> StatusChip(t.valid, cs.tertiary)
    }
}
