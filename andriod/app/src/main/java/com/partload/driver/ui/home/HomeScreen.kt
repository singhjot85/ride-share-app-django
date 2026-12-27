package com.partload.driver.ui.home

import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.slideOutHorizontally
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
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
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.ArrowForward
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.Error
import androidx.compose.material.icons.filled.LocationOn
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Route
import androidx.compose.material.icons.filled.TripOrigin
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.RadioButton
import androidx.compose.material3.RadioButtonDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.unit.dp
import com.partload.driver.data.documents.VerificationStatus
import com.partload.driver.data.transit.TripFailure
import com.partload.driver.domain.AddressDraft
import com.partload.driver.domain.Place
import com.partload.driver.domain.RouteOption
import com.partload.driver.domain.TrafficLevel
import com.partload.driver.ui.components.AppCard
import com.partload.driver.ui.components.PartLoadButton
import com.partload.driver.ui.components.StepProgress
import com.partload.driver.ui.i18n.LocalStrings
import com.partload.driver.ui.i18n.Strings
import com.partload.driver.util.formatKg
import com.partload.driver.util.rideDateTime
import java.time.LocalDateTime
import java.util.Locale
import kotlin.math.roundToInt

@Composable
fun HomeScreen(
    state: HomeUiState,
    allPlaces: List<Place>,
    onUploadDocuments: () -> Unit,
    onSourcePicked: (Place) -> Unit,
    onDestinationPicked: (Place) -> Unit,
    onSaveAddress: suspend (AddressDraft) -> Result<Place>,
    onSwap: () -> Unit,
    onPlaceQueryChange: (String) -> Unit = {},
    onVehiclePicked: (String) -> Unit,
    onRemainingLoadChange: (String) -> Unit,
    onDepartureChange: (LocalDateTime) -> Unit,
    onEtaChange: (days: Int, hours: Int, minutes: Int) -> Unit,
    onPriceChange: (String) -> Unit,
    onDetourChange: (String) -> Unit,
    onAllowHazardousChange: (Boolean) -> Unit,
    onPublishRide: () -> Unit,
    onDismissPublishResult: () -> Unit,
    onNextToSummary: () -> Unit,
    onRouteOptionSelected: (String) -> Unit,
    onRetryRouteSuggestions: () -> Unit,
    onHomeScreenEnter: () -> Unit,
    onHomeScreenExit: () -> Unit,
    onBackToRoute: () -> Unit,
    onNextToDetails: () -> Unit,
    onBackToSummary: () -> Unit,
    onCancelEditing: () -> Unit,
    onViewPublishedRides: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val t = LocalStrings.current
    val step = state.rideStep

    DisposableEffect(Unit) {
        onHomeScreenEnter()
        onDispose { onHomeScreenExit() }
    }

    BackHandler(enabled = step != RideStep.ROUTE) {
        if (step == RideStep.DETAILS) onBackToSummary() else onBackToRoute()
    }

    Column(
        modifier = modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 16.dp, vertical = 8.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        AnimatedContent(
            targetState = step,
            transitionSpec = {
                val dir = if (targetState.ordinal > initialState.ordinal) 1 else -1
                (fadeIn(tween(250)) + slideInHorizontally(tween(300)) { dir * it / 5 }) togetherWith
                    (fadeOut(tween(150)) + slideOutHorizontally(tween(300)) { -dir * it / 5 })
            },
            label = "rideStep",
        ) { current ->
            when (current) {
                RideStep.ROUTE -> RouteStep(
                    state = state,
                    allPlaces = allPlaces,
                    onUploadDocuments = onUploadDocuments,
                    onSourcePicked = onSourcePicked,
                    onDestinationPicked = onDestinationPicked,
                    onSaveAddress = onSaveAddress,
                    onSwap = onSwap,
                    onPlaceQueryChange = onPlaceQueryChange,
                    onNext = onNextToSummary,
                    onCancelEditing = onCancelEditing,
                )
                RideStep.SUMMARY -> SummaryStep(
                    state = state,
                    onBack = onBackToRoute,
                    onEditRoute = onBackToRoute,
                    onRouteOptionSelected = onRouteOptionSelected,
                    onRetryRouteSuggestions = onRetryRouteSuggestions,
                    onDismissPublishError = onDismissPublishResult,
                    onNext = onNextToDetails,
                )
                RideStep.DETAILS -> DetailsStep(
                    state = state,
                    onVehiclePicked = onVehiclePicked,
                    onRemainingLoadChange = onRemainingLoadChange,
                    onDepartureChange = onDepartureChange,
                    onEtaChange = onEtaChange,
                    onPriceChange = onPriceChange,
                    onDetourChange = onDetourChange,
                    onAllowHazardousChange = onAllowHazardousChange,
                    onPublishRide = onPublishRide,
                    onDismissPublishResult = onDismissPublishResult,
                    onBack = onBackToSummary,
                    onEditRoute = onBackToRoute,
                )
            }
        }
        Spacer(Modifier.height(16.dp))
    }

    if (state.publishPhase == PublishPhase.SUCCESS && state.publishedTripId != null) {
        PublishSuccessDialog(
            tripId = state.publishedTripId,
            routeLabel = if (state.source != null && state.destination != null) {
                "${state.source.city} → ${state.destination.city}"
            } else {
                null
            },
            onViewRides = onViewPublishedRides,
            onDismiss = onDismissPublishResult,
        )
    }
}

@Composable
private fun RouteStep(
    state: HomeUiState,
    allPlaces: List<Place>,
    onUploadDocuments: () -> Unit,
    onSourcePicked: (Place) -> Unit,
    onDestinationPicked: (Place) -> Unit,
    onSaveAddress: suspend (AddressDraft) -> Result<Place>,
    onSwap: () -> Unit,
    onPlaceQueryChange: (String) -> Unit,
    onNext: () -> Unit,
    onCancelEditing: () -> Unit,
) {
    val t = LocalStrings.current
    val cs = MaterialTheme.colorScheme
    val status = state.verificationStatus
    Column(verticalArrangement = Arrangement.spacedBy(16.dp)) {
        Text("${t.hello}, ${state.profile.firstName}", style = MaterialTheme.typography.headlineSmall)

        if (status != null && status != VerificationStatus.VERIFIED) {
            VerificationBanner(status = status, onUploadDocuments = onUploadDocuments)
        }

        VehicleDriverCard(
            profile = state.profile,
            details = state.details,
            vehicle = state.vehicle,
            isVerified = state.isVerified,
        )

        if (state.editingTripId != null) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .background(cs.primaryContainer.copy(alpha = 0.18f), RoundedCornerShape(14.dp))
                    .padding(start = 14.dp, end = 6.dp, top = 8.dp, bottom = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(Icons.Filled.Edit, null, tint = cs.primary, modifier = Modifier.size(20.dp))
                Spacer(Modifier.width(10.dp))
                Text(t.editingRide, style = MaterialTheme.typography.titleSmall, modifier = Modifier.weight(1f))
                TextButton(onClick = onCancelEditing) { Text(t.cancel) }
            }
        }

        StepHeader(step = 1, title = t.routeStepTitle, onBack = null)
        AppCard {
            Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
                RoutePicker(
                    source = state.source,
                    destination = state.destination,
                    allPlaces = allPlaces,
                    onSourcePicked = onSourcePicked,
                    onDestinationPicked = onDestinationPicked,
                    onSaveAddress = onSaveAddress,
                    onSwap = onSwap,
                    onPlaceQueryChange = onPlaceQueryChange,
                )
            }
        }
        PartLoadButton(onClick = onNext, enabled = state.canContinueRoute, modifier = Modifier.fillMaxWidth()) {
            Text(t.next)
            Spacer(Modifier.width(8.dp))
            Icon(Icons.AutoMirrored.Filled.ArrowForward, null, modifier = Modifier.size(20.dp))
        }
        val hint = when {
            state.source == null || state.destination == null -> t.chooseBoth
            state.source == state.destination -> t.completeDetails
            else -> null
        }
        if (hint != null) {
            Text(hint, style = MaterialTheme.typography.bodySmall, color = cs.secondary)
        }
    }
}

@Composable
private fun SummaryStep(
    state: HomeUiState,
    onBack: () -> Unit,
    onEditRoute: () -> Unit,
    onRouteOptionSelected: (String) -> Unit,
    onRetryRouteSuggestions: () -> Unit,
    onDismissPublishError: () -> Unit,
    onNext: () -> Unit,
) {
    val t = LocalStrings.current
    val cs = MaterialTheme.colorScheme
    var reviewDarkMap by rememberSaveable { mutableStateOf(false) }
    val selectedGeometry = state.selectedRouteOption?.geometry.orEmpty()
    Column(verticalArrangement = Arrangement.spacedBy(16.dp)) {
        StepHeader(step = 2, title = t.reviewRouteTitle, onBack = onBack)
        RouteSummaryCard(state = state, onEdit = onEditRoute)

        if (state.publishPhase == PublishPhase.ERROR) {
            ErrorCard(message = publishErrorText(state, t), onDismiss = onDismissPublishError)
        }

        // Route map: draws the selected backend LineString geometry.
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .height(260.dp)
                .clip(RoundedCornerShape(20.dp))
                .border(1.dp, cs.outlineVariant, RoundedCornerShape(20.dp))
                .background(cs.surfaceContainerLowest),
        ) {
            PlaceMapPreview(
                previewPlace = state.source,
                otherPlace = state.destination,
                darkMap = reviewDarkMap,
                onDarkMapChange = { reviewDarkMap = it },
                interactive = false,
                label = if (state.source != null && state.destination != null) {
                    "${state.source.city} → ${state.destination.city}"
                } else null,
                routeGeometry = selectedGeometry,
                showRouteLine = selectedGeometry.size >= 2,
                modifier = Modifier.matchParentSize(),
            )
        }

        Text(t.chooseRoute, style = MaterialTheme.typography.titleMedium)
        when {
            state.routeOptionsLoading && state.routeOptions.isEmpty() -> {
                RouteSearchingRow(text = t.routeSearching)
            }
            state.routeOptionsError != null -> {
                RouteErrorWithRetry(
                    message = routeErrorText(state.routeOptionsError, t),
                    retryLabel = t.retry,
                    onRetry = onRetryRouteSuggestions,
                )
            }
            state.routeOptions.isEmpty() -> {
                RouteErrorWithRetry(
                    message = t.noRoutesFound,
                    retryLabel = t.retry,
                    onRetry = onRetryRouteSuggestions,
                )
            }
            else -> {
                state.routeOptions.forEach { option ->
                    RouteOptionCard(
                        option = option,
                        selected = option.id == state.selectedRouteId,
                        onClick = { onRouteOptionSelected(option.id) },
                    )
                }
                if (state.selectedRouteOption == null) {
                    Text(t.selectRoute, style = MaterialTheme.typography.bodySmall, color = cs.error)
                }
            }
        }
        Text(t.routeNote, style = MaterialTheme.typography.bodySmall, color = cs.secondary)

        PartLoadButton(
            onClick = onNext,
            enabled = state.canContinueToDetails,
            modifier = Modifier.fillMaxWidth(),
        ) {
            Text(t.next)
            Spacer(Modifier.width(8.dp))
            Icon(Icons.AutoMirrored.Filled.ArrowForward, null, modifier = Modifier.size(20.dp))
        }
    }
}

@Composable
private fun RouteSearchingRow(text: String) {
    val cs = MaterialTheme.colorScheme
    Row(verticalAlignment = Alignment.CenterVertically) {
        CircularProgressIndicator(modifier = Modifier.size(20.dp), strokeWidth = 2.dp)
        Spacer(Modifier.width(10.dp))
        Text(text, style = MaterialTheme.typography.bodySmall, color = cs.secondary)
    }
}

@Composable
private fun RouteErrorWithRetry(message: String, retryLabel: String, onRetry: () -> Unit) {
    val cs = MaterialTheme.colorScheme
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .background(cs.error.copy(alpha = 0.12f), RoundedCornerShape(16.dp))
            .padding(start = 14.dp, end = 6.dp, top = 10.dp, bottom = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(Icons.Filled.Error, null, tint = cs.error, modifier = Modifier.size(22.dp))
        Spacer(Modifier.width(10.dp))
        Text(
            message,
            style = MaterialTheme.typography.bodySmall,
            color = cs.onSurface,
            modifier = Modifier.weight(1f),
        )
        TextButton(onClick = onRetry) {
            Icon(Icons.Filled.Refresh, null, modifier = Modifier.size(18.dp))
            Spacer(Modifier.width(6.dp))
            Text(retryLabel)
        }
    }
}

@Composable
private fun RouteOptionCard(option: RouteOption, selected: Boolean, onClick: () -> Unit) {
    val t = LocalStrings.current
    val cs = MaterialTheme.colorScheme
    val trafficText = when (option.traffic) {
        TrafficLevel.FREE_FLOW -> t.trafficFree
        TrafficLevel.MODERATE -> t.trafficModerate
        TrafficLevel.HEAVY -> t.trafficHeavy
        TrafficLevel.UNKNOWN -> null
    }
    Surface(
        onClick = onClick,
        shape = MaterialTheme.shapes.large,
        color = if (selected) cs.primaryContainer.copy(alpha = 0.18f) else cs.surfaceContainerLowest,
        border = BorderStroke(
            if (selected) 1.5.dp else 1.dp,
            if (selected) cs.primary else cs.outlineVariant,
        ),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                RadioButton(
                    selected = selected,
                    onClick = onClick,
                    colors = RadioButtonDefaults.colors(selectedColor = cs.primary),
                )
                Spacer(Modifier.width(4.dp))
                Column(modifier = Modifier.weight(1f)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(formatRouteDuration(option.durationMinutes), style = MaterialTheme.typography.titleMedium)
                        if (option.isRecommended) {
                            Spacer(Modifier.width(8.dp))
                            Surface(shape = RoundedCornerShape(50), color = cs.primary) {
                                Text(
                                    t.recommended,
                                    style = MaterialTheme.typography.labelSmall,
                                    color = cs.onPrimary,
                                    modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp),
                                )
                            }
                        }
                    }
                    Text(
                        buildString {
                            append("${formatRouteDistanceKm(option.distanceKm)} ${t.km}")
                            if (trafficText != null) append(" • ${t.traffic}: $trafficText")
                        },
                        style = MaterialTheme.typography.bodySmall,
                        color = cs.secondary,
                        maxLines = 1,
                    )
                }
                option.estimatedCostInr?.let { cost ->
                    Column(horizontalAlignment = Alignment.End) {
                        Text("₹${cost.toInt()}", style = MaterialTheme.typography.titleMedium, color = cs.primary)
                        Text(t.estimatedCost, style = MaterialTheme.typography.labelSmall, color = cs.secondary)
                    }
                }
            }
            if (option.viaCities.isNotEmpty()) {
                Row {
                    Icon(Icons.Filled.Route, null, tint = cs.secondary, modifier = Modifier.size(16.dp))
                    Spacer(Modifier.width(8.dp))
                    Text(
                        "${t.viaCities}: ${option.viaCities.joinToString(" → ")}",
                        style = MaterialTheme.typography.bodySmall,
                        color = cs.secondary,
                    )
                }
            }
        }
    }
}

private fun formatRouteDistanceKm(distanceKm: Double): String {
    val rounded = (distanceKm * 10.0).roundToInt() / 10.0
    return if (rounded % 1.0 == 0.0) {
        rounded.toInt().toString()
    } else {
        String.format(Locale.US, "%.1f", rounded)
    }
}

private fun formatRouteDuration(totalMinutes: Double): String {
    val mins = totalMinutes.roundToInt().coerceAtLeast(1)
    val days = mins / 1440
    val hours = (mins % 1440) / 60
    val rem = mins % 60
    return when {
        days > 0 -> "${days}d ${hours} hr"
        hours > 0 -> "${hours} hr ${rem} min"
        else -> "${rem} min"
    }
}

@Composable
private fun DetailsStep(
    state: HomeUiState,
    onVehiclePicked: (String) -> Unit,
    onRemainingLoadChange: (String) -> Unit,
    onDepartureChange: (LocalDateTime) -> Unit,
    onEtaChange: (days: Int, hours: Int, minutes: Int) -> Unit,
    onPriceChange: (String) -> Unit,
    onDetourChange: (String) -> Unit,
    onAllowHazardousChange: (Boolean) -> Unit,
    onPublishRide: () -> Unit,
    onDismissPublishResult: () -> Unit,
    onBack: () -> Unit,
    onEditRoute: () -> Unit,
) {
    val t = LocalStrings.current
    val cs = MaterialTheme.colorScheme
    Column(verticalArrangement = Arrangement.spacedBy(16.dp)) {
        StepHeader(step = 3, title = t.rideDetailsTitle, onBack = onBack)
        RouteSummaryMini(state = state, onEdit = onEditRoute)
        if (state.publishPhase == PublishPhase.ERROR) {
            ErrorCard(message = publishErrorText(state, t), onDismiss = onDismissPublishResult)
        }
        AppCard {
            Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
                RideDetailsFields(
                    state = state,
                    onVehiclePicked = onVehiclePicked,
                    onRemainingLoadChange = onRemainingLoadChange,
                    onDepartureChange = onDepartureChange,
                    onEtaChange = onEtaChange,
                    onPriceChange = onPriceChange,
                    onDetourChange = onDetourChange,
                    onAllowHazardousChange = onAllowHazardousChange,
                )
                RideSummary(state)
                PartLoadButton(
                    onClick = onPublishRide,
                    enabled = state.canPublish,
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    if (state.publishPhase == PublishPhase.PUBLISHING) {
                        CircularProgressIndicator(modifier = Modifier.size(20.dp), strokeWidth = 2.dp)
                        Spacer(Modifier.width(10.dp))
                        Text(t.publishing)
                    } else {
                        Icon(Icons.AutoMirrored.Filled.Send, null, modifier = Modifier.size(20.dp))
                        Spacer(Modifier.width(8.dp))
                        Text(t.publishRide)
                    }
                }
                val hint = publishHint(state, t)
                if (hint != null && state.publishPhase == PublishPhase.IDLE) {
                    Text(hint, style = MaterialTheme.typography.bodySmall, color = cs.secondary)
                }
            }
        }
    }
}

@Composable
private fun StepHeader(step: Int, title: String, onBack: (() -> Unit)?) {
    val t = LocalStrings.current
    val cs = MaterialTheme.colorScheme
    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            if (onBack != null) {
                IconButton(onClick = onBack) {
                    Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = t.back)
                }
            }
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    "${t.step} $step ${t.of} 3",
                    style = MaterialTheme.typography.labelSmall, color = cs.primary,
                )
                Text(title, style = MaterialTheme.typography.headlineMedium)
            }
        }
        StepProgress(current = step, total = 3)
    }
}

@Composable
private fun RouteSummaryCard(state: HomeUiState, onEdit: () -> Unit) {
    val t = LocalStrings.current
    val cs = MaterialTheme.colorScheme
    AppCard {
        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Filled.Route, null, tint = cs.primary, modifier = Modifier.size(20.dp))
                Spacer(Modifier.width(8.dp))
                Text(t.reviewRouteTitle.uppercase(), style = MaterialTheme.typography.labelMedium, color = cs.onSurfaceVariant)
                Spacer(Modifier.weight(1f))
                IconButton(
                    onClick = onEdit,
                    modifier = Modifier.background(cs.surfaceContainerLowest, CircleShape),
                ) {
                    Icon(Icons.Filled.Edit, contentDescription = t.edit, tint = cs.primary, modifier = Modifier.size(20.dp))
                }
            }
            Row {
                Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.width(28.dp)) {
                    Icon(Icons.Filled.TripOrigin, null, tint = cs.primary, modifier = Modifier.size(24.dp))
                    Box(modifier = Modifier.width(2.dp).height(34.dp).background(cs.outlineVariant))
                    Icon(Icons.Filled.LocationOn, null, tint = cs.tertiary, modifier = Modifier.size(24.dp))
                }
                Spacer(Modifier.width(12.dp))
                Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(18.dp)) {
                    Column {
                        Text(t.from.uppercase(), style = MaterialTheme.typography.labelSmall, color = cs.primary)
                        Text(state.source?.city ?: "—", style = MaterialTheme.typography.titleLarge)
                        Text(state.source?.state.orEmpty(), style = MaterialTheme.typography.bodySmall, color = cs.secondary)
                    }
                    Column {
                        Text(t.to.uppercase(), style = MaterialTheme.typography.labelSmall, color = cs.primary)
                        Text(state.destination?.city ?: "—", style = MaterialTheme.typography.titleLarge)
                        Text(state.destination?.state.orEmpty(), style = MaterialTheme.typography.bodySmall, color = cs.secondary)
                    }
                }
            }
        }
    }
}

@Composable
private fun RouteSummaryMini(state: HomeUiState, onEdit: () -> Unit) {
    val t = LocalStrings.current
    val cs = MaterialTheme.colorScheme
    Row(
        modifier = Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(Icons.Filled.Route, null, tint = cs.primary, modifier = Modifier.size(20.dp))
        Spacer(Modifier.width(10.dp))
        Text(
            "${state.source?.city.orEmpty()} → ${state.destination?.city.orEmpty()}",
            style = MaterialTheme.typography.titleSmall,
            modifier = Modifier.weight(1f),
        )
        IconButton(
            onClick = onEdit,
            modifier = Modifier.background(cs.surfaceContainerLowest, CircleShape),
        ) {
            Icon(Icons.Filled.Edit, contentDescription = t.edit, tint = cs.primary, modifier = Modifier.size(18.dp))
        }
    }
}

@Composable
private fun RideSummary(state: HomeUiState) {
    val t = LocalStrings.current
    val cs = MaterialTheme.colorScheme
    val rows = buildList {
        add(t.departureLabel to rideDateTime(state.departureAt))
        add(t.etaLabel to "${t.arrives} ${rideDateTime(state.etaAt)}")
        state.loadKg?.let { add(t.remainingLoad to "${formatKg(it)} ${t.kg}") }
        if (state.pricePerKg.isNotBlank()) {
            add(t.proposedPrice to "₹${state.pricePerKg} /${t.kg}")
        }
        if (state.maxDetourKm.isNotBlank()) {
            add(t.maxDetour to "${state.maxDetourKm} ${t.km}")
        }
        add(t.allowHazardous to if (state.allowsHazardous) t.yes else t.no)
    }
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        HorizontalDivider(color = cs.outlineVariant.copy(alpha = 0.6f))
        rows.forEach { (label, value) ->
            Row(modifier = Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text(
                    label.uppercase(), style = MaterialTheme.typography.labelSmall, color = cs.outline,
                    modifier = Modifier.width(118.dp),
                )
                Text(value, style = MaterialTheme.typography.titleSmall, modifier = Modifier.weight(1f))
            }
        }
    }
}

@Composable
private fun ErrorCard(message: String, onDismiss: () -> Unit) {
    val t = LocalStrings.current
    val cs = MaterialTheme.colorScheme
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .background(cs.error.copy(alpha = 0.12f), RoundedCornerShape(16.dp))
            .padding(start = 16.dp, end = 6.dp, top = 12.dp, bottom = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(Icons.Filled.Error, null, tint = cs.error, modifier = Modifier.size(28.dp))
        Spacer(Modifier.width(10.dp))
        Text(message, style = MaterialTheme.typography.bodyMedium, color = cs.onSurface, modifier = Modifier.weight(1f))
        IconButton(onClick = onDismiss) {
            Icon(Icons.Filled.Close, contentDescription = t.closeResults, tint = cs.error)
        }
    }
}

private fun routeErrorText(failure: TripFailure, t: Strings): String = when (failure) {
    TripFailure.RouteUnavailable -> t.errRouteUnavailable
    TripFailure.Timeout -> t.errRouteTimeout
    TripFailure.RouteExpired -> t.errRouteExpired
    TripFailure.Network -> t.errRouteNetwork
    TripFailure.NotDriver -> t.errNotDriver
    TripFailure.Unauthorized -> t.errSessionExpired
    else -> t.errRouteGeneric
}

private fun publishErrorText(state: HomeUiState, t: Strings): String {
    val backend = state.publishErrorMessage?.takeIf { it.isNotBlank() }
    return when (state.publishError) {
        TripFailure.NotDriver -> t.errNotDriver
        TripFailure.Unauthorized -> t.errSessionExpired
        TripFailure.Network -> t.errNetworkPublish
        TripFailure.VehicleMissing -> t.errVehicleMissing
        TripFailure.RouteUnavailable -> t.errRouteUnavailable
        TripFailure.Timeout -> t.errRouteTimeout
        TripFailure.RouteExpired, TripFailure.RouteMismatch -> t.errRouteStale
        TripFailure.InvalidTrip, TripFailure.AddressFailed -> backend ?: t.errPublishGeneric
        else -> backend ?: t.errPublishGeneric
    }
}

private fun publishHint(state: HomeUiState, t: Strings): String? = when {
    !state.isVerified -> t.verifyFirst
    state.source == null || state.destination == null -> t.chooseBoth
    state.source == state.destination -> t.completeDetails
    state.vehiclesLoading -> t.loadingVehicles
    state.selectedVehicle == null -> t.errVehicleMissing
    state.selectedRouteOption == null -> t.selectRoute
    state.exceedsVehicleCapacity -> t.loadExceedsCapacity
    !state.canPublish -> t.completeDetails
    else -> null
}
