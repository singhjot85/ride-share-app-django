package com.partload.driver.ui.home

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.filled.AccessTime
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.LocalShipping
import androidx.compose.material.icons.filled.Schedule
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DatePicker
import androidx.compose.material3.DatePickerDialog
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExposedDropdownMenuBox
import androidx.compose.material3.ExposedDropdownMenuDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.MenuAnchorType
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TimePicker
import androidx.compose.material3.rememberDatePickerState
import androidx.compose.material3.rememberTimePickerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.partload.driver.data.transit.BackendVehicle
import com.partload.driver.ui.components.partLoadFieldColors
import com.partload.driver.ui.i18n.LocalStrings
import com.partload.driver.util.formatKg
import com.partload.driver.util.rideDateTime
import java.time.Instant
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.ZoneOffset

@Composable
fun RideDetailsFields(
    state: HomeUiState,
    onVehiclePicked: (String) -> Unit,
    onRemainingLoadChange: (String) -> Unit,
    onDepartureChange: (LocalDateTime) -> Unit,
    onEtaChange: (days: Int, hours: Int, minutes: Int) -> Unit,
    onPriceChange: (String) -> Unit,
    onDetourChange: (String) -> Unit,
    onAllowHazardousChange: (Boolean) -> Unit,
    modifier: Modifier = Modifier,
) {
    val t = LocalStrings.current
    Column(modifier = modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(14.dp)) {
        VehicleField(state = state, onSelect = onVehiclePicked)
        NumberField(
            label = t.remainingLoad,
            value = state.remainingLoadKg,
            onValueChange = onRemainingLoadChange,
            suffix = t.kg,
            placeholder = "0",
        )
        DepartureField(value = state.departureAt, onChange = onDepartureChange, modifier = Modifier.fillMaxWidth())
        EtaField(state = state, onChange = onEtaChange, modifier = Modifier.fillMaxWidth())
        NumberField(
            label = t.proposedPrice,
            value = state.pricePerKg,
            onValueChange = onPriceChange,
            prefix = "₹ ",
            suffix = "/kg",
            placeholder = "0",
        )
        NumberField(
            label = t.maxDetour,
            value = state.maxDetourKm,
            onValueChange = onDetourChange,
            suffix = t.km,
            placeholder = "5",
        )
        HazardousRow(checked = state.allowsHazardous, onChange = onAllowHazardousChange)
    }
}

@Composable
private fun FieldLabel(text: String, icon: ImageVector? = null) {
    val cs = MaterialTheme.colorScheme
    Row(verticalAlignment = Alignment.CenterVertically) {
        if (icon != null) {
            Icon(icon, contentDescription = null, tint = cs.primary, modifier = Modifier.size(16.dp))
            Spacer(Modifier.width(6.dp))
        }
        Text(text.uppercase(), style = MaterialTheme.typography.labelMedium, color = cs.onSurfaceVariant)
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun VehicleField(state: HomeUiState, onSelect: (String) -> Unit) {
    val t = LocalStrings.current
    var expanded by remember { mutableStateOf(false) }
    val selected = state.selectedVehicle
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        FieldLabel(t.vehicleLabel, Icons.Filled.LocalShipping)
        ExposedDropdownMenuBox(
            expanded = expanded,
            onExpandedChange = { if (state.vehicles.isNotEmpty()) expanded = !expanded },
        ) {
            OutlinedTextField(
                value = when {
                    state.vehiclesLoading -> t.loadingVehicles
                    selected != null -> selected.label
                    else -> t.noVehicle
                },
                onValueChange = {},
                readOnly = true,
                enabled = selected != null || state.vehiclesLoading,
                modifier = Modifier.fillMaxWidth().menuAnchor(MenuAnchorType.PrimaryNotEditable),
                leadingIcon = { Icon(Icons.Filled.LocalShipping, contentDescription = null, tint = MaterialTheme.colorScheme.primary) },
                trailingIcon = { ExposedDropdownMenuDefaults.TrailingIcon(expanded = expanded) },
                supportingText = selected?.capacityKg?.let { kg ->
                    { Text("${t.capacity} ${formatKg(kg)} ${t.kg}") }
                },
                singleLine = true,
                colors = partLoadFieldColors(),
                shape = MaterialTheme.shapes.small,
            )
            ExposedDropdownMenu(expanded = expanded, onDismissRequest = { expanded = false }) {
                state.vehicles.forEach { vehicle ->
                    DropdownMenuItem(
                        text = { VehicleMenuText(vehicle, selected) },
                        onClick = {
                            onSelect(vehicle.id)
                            expanded = false
                        },
                        trailingIcon = {
                            if (vehicle.id == selected?.id) {
                                Icon(Icons.Filled.Check, contentDescription = null, tint = MaterialTheme.colorScheme.primary)
                            }
                        },
                    )
                }
            }
        }
    }
}

@Composable
private fun VehicleMenuText(vehicle: BackendVehicle, selected: BackendVehicle?) {
    val t = LocalStrings.current
    Column {
        Text(vehicle.label, style = MaterialTheme.typography.titleSmall)
        vehicle.capacityKg?.let { kg ->
            Text(
                "${t.capacity} ${formatKg(kg)} ${t.kg}",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.secondary,
            )
        }
    }
}

@Composable
private fun NumberField(
    label: String,
    value: String,
    onValueChange: (String) -> Unit,
    suffix: String? = null,
    prefix: String? = null,
    placeholder: String,
    modifier: Modifier = Modifier,
) {
    Column(modifier = modifier, verticalArrangement = Arrangement.spacedBy(6.dp)) {
        FieldLabel(label)
        OutlinedTextField(
            value = value,
            onValueChange = onValueChange,
            modifier = Modifier.fillMaxWidth(),
            singleLine = true,
            placeholder = { Text(placeholder) },
            prefix = prefix?.let { { Text(it) } },
            suffix = suffix?.let { { Text(it) } },
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
            colors = partLoadFieldColors(),
            shape = MaterialTheme.shapes.small,
        )
    }
}

@Composable
private fun PickerBox(
    label: String,
    value: String,
    subValue: String?,
    icon: ImageVector,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val cs = MaterialTheme.colorScheme
    Surface(
        onClick = onClick,
        shape = MaterialTheme.shapes.large,
        color = cs.surfaceContainerLowest,
        border = BorderStroke(1.dp, cs.outlineVariant),
        modifier = modifier.heightIn(min = 68.dp),
    ) {
        Row(
            modifier = Modifier.padding(start = 12.dp, end = 12.dp, top = 10.dp, bottom = 10.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Box(
                modifier = Modifier.size(42.dp).background(cs.primaryContainer.copy(alpha = 0.16f), CircleShape),
                contentAlignment = Alignment.Center,
            ) {
                Icon(icon, contentDescription = null, tint = cs.primary, modifier = Modifier.size(22.dp))
            }
            Spacer(Modifier.width(12.dp))
            Column(modifier = Modifier.weight(1f)) {
                Text(label.uppercase(), style = MaterialTheme.typography.labelSmall, color = cs.primary)
                Text(value, style = MaterialTheme.typography.titleMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
                if (subValue != null) {
                    Text(subValue, style = MaterialTheme.typography.bodySmall, color = cs.secondary, maxLines = 1, overflow = TextOverflow.Ellipsis)
                }
            }
            Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, contentDescription = null, tint = cs.outline)
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun DepartureField(value: LocalDateTime, onChange: (LocalDateTime) -> Unit, modifier: Modifier = Modifier) {
    val t = LocalStrings.current
    var showDate by remember { mutableStateOf(false) }
    var showTime by remember { mutableStateOf(false) }
    var pickedDate by remember { mutableStateOf(value.toLocalDate()) }

    PickerBox(
        label = t.departureLabel,
        value = rideDateTime(value),
        subValue = null,
        icon = Icons.Filled.Schedule,
        onClick = { showDate = true },
        modifier = modifier,
    )

    if (showDate) {
        val dateState = rememberDatePickerState(
            initialSelectedDateMillis = value.toLocalDate().atStartOfDay(ZoneOffset.UTC).toInstant().toEpochMilli(),
        )
        DatePickerDialog(
            onDismissRequest = { showDate = false },
            confirmButton = {
                TextButton(onClick = {
                    val millis = dateState.selectedDateMillis
                    if (millis != null) {
                        pickedDate = Instant.ofEpochMilli(millis).atZone(ZoneOffset.UTC).toLocalDate()
                    }
                    showDate = false
                    showTime = true
                }) { Text(t.confirm) }
            },
            dismissButton = {
                TextButton(onClick = { showDate = false }) { Text(t.cancel) }
            },
        ) {
            DatePicker(state = dateState)
        }
    }

    if (showTime) {
        val timeState = rememberTimePickerState(
            initialHour = value.hour, initialMinute = value.minute, is24Hour = false,
        )
        AlertDialog(
            onDismissRequest = { showTime = false },
            title = { Text(t.departureLabel) },
            text = { TimePicker(state = timeState) },
            confirmButton = {
                TextButton(onClick = {
                    onChange(
                        pickedDate.atTime(timeState.hour, timeState.minute)
                    )
                    showTime = false
                }) { Text(t.confirm) }
            },
            dismissButton = {
                TextButton(onClick = { showTime = false }) { Text(t.cancel) }
            },
        )
    }
}

@Composable
private fun EtaField(state: HomeUiState, onChange: (days: Int, hours: Int, minutes: Int) -> Unit, modifier: Modifier = Modifier) {
    val t = LocalStrings.current
    var show by remember { mutableStateOf(false) }
    val summary = listOfNotNull(
        if (state.etaDays > 0) "${state.etaDays} ${t.etaDays.lowercase()}" else null,
        if (state.etaHours > 0) "${state.etaHours} ${t.etaHours.lowercase()}" else null,
        if (state.etaMinutes > 0) "${state.etaMinutes} ${t.etaMinutes.lowercase()}" else null,
    ).joinToString(" · ").ifBlank { "0 ${t.etaMinutes.lowercase()}" }

    PickerBox(
        label = t.etaLabel,
        value = summary,
        subValue = "${t.arrives} ${rideDateTime(state.etaAt)}",
        icon = Icons.Filled.AccessTime,
        onClick = { show = true },
        modifier = modifier,
    )

    if (show) {
        var days by remember(state.etaDays) { mutableStateOf(state.etaDays.toString()) }
        var hours by remember(state.etaHours) { mutableStateOf(state.etaHours.toString()) }
        var minutes by remember(state.etaMinutes) { mutableStateOf(state.etaMinutes.toString()) }
        val preview = state.departureAt
            .plusDays((days.toIntOrNull() ?: 0).toLong())
            .plusHours((hours.toIntOrNull() ?: 0).toLong())
            .plusMinutes((minutes.toIntOrNull() ?: 0).toLong())
        AlertDialog(
            onDismissRequest = { show = false },
            title = { Text(t.etaLabel) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        NumberField(t.etaDays, days, { days = it.filter { c -> c.isDigit() }.take(2) }, placeholder = "0", modifier = Modifier.weight(1f))
                        NumberField(t.etaHours, hours, { hours = it.filter { c -> c.isDigit() }.take(2) }, placeholder = "0", modifier = Modifier.weight(1f))
                        NumberField(t.etaMinutes, minutes, { minutes = it.filter { c -> c.isDigit() }.take(2) }, placeholder = "0", modifier = Modifier.weight(1f))
                    }
                    Text(
                        "${t.arrives} ${rideDateTime(preview)}",
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.secondary,
                    )
                }
            },
            confirmButton = {
                TextButton(onClick = {
                    onChange(
                        days.toIntOrNull() ?: 0,
                        hours.toIntOrNull() ?: 0,
                        minutes.toIntOrNull() ?: 0,
                    )
                    show = false
                }) { Text(t.confirm) }
            },
            dismissButton = {
                TextButton(onClick = { show = false }) { Text(t.cancel) }
            },
        )
    }
}

@Composable
private fun HazardousRow(checked: Boolean, onChange: (Boolean) -> Unit) {
    val t = LocalStrings.current
    val cs = MaterialTheme.colorScheme
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .heightIn(min = 64.dp)
            .background(cs.surfaceContainerLowest, MaterialTheme.shapes.large)
            .clickable { onChange(!checked) }
            .padding(horizontal = 12.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(
            modifier = Modifier.size(42.dp).background(Color(0xFFE0A100).copy(alpha = 0.16f), CircleShape),
            contentAlignment = Alignment.Center,
        ) {
            Icon(Icons.Filled.Warning, contentDescription = null, tint = Color(0xFFE0A100), modifier = Modifier.size(22.dp))
        }
        Spacer(Modifier.width(12.dp))
        Column(modifier = Modifier.weight(1f)) {
            Text(t.allowHazardous, style = MaterialTheme.typography.titleMedium)
            Text(t.allowHazardousSub, style = MaterialTheme.typography.bodySmall, color = cs.secondary)
        }
        Switch(checked = checked, onCheckedChange = onChange)
    }
}
