package com.partload.driver.ui.home

import android.Manifest
import android.annotation.SuppressLint
import android.content.Context
import android.content.pm.PackageManager
import android.location.Location
import android.location.LocationListener
import android.location.LocationManager
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.core.animateDpAsState
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.filled.DarkMode
import androidx.compose.material.icons.filled.LightMode
import androidx.compose.material.icons.filled.LocationOn
import androidx.compose.material.icons.filled.MyLocation
import androidx.compose.material.icons.filled.SwapVert
import androidx.compose.material.icons.filled.TripOrigin
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.core.content.ContextCompat
import com.partload.driver.data.transit.PlaceCoordinates
import com.partload.driver.domain.AddressDraft
import com.partload.driver.domain.Place
import com.partload.driver.ui.components.partLoadFieldColors
import com.partload.driver.ui.i18n.LocalStrings
import kotlinx.coroutines.launch
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.sin
import kotlin.math.sqrt

@Composable
fun RoutePicker(
    source: Place?,
    destination: Place?,
    allPlaces: List<Place>,
    onSourcePicked: (Place) -> Unit,
    onDestinationPicked: (Place) -> Unit,
    onSaveAddress: suspend (AddressDraft) -> Result<Place>,
    onSwap: () -> Unit,
    onPlaceQueryChange: (String) -> Unit = {},
    modifier: Modifier = Modifier,
) {
    val t = LocalStrings.current
    var picking by rememberSaveable { mutableStateOf(0) }
    var swapTurns by remember { mutableStateOf(0) }
    val swapAngle by animateFloatAsState(swapTurns * 180f, tween(350), label = "swap")

    // Map starts on the light (Positron) basemap; the floating toggle on
    // the map switches it to the dark basemap. Remembered across rotation
    // and shared by the preview below and the full-screen picker.
    var darkMap by rememberSaveable { mutableStateOf(false) }

    Column(modifier = modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Box(modifier = Modifier.fillMaxWidth()) {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                PlaceBox(
                    caption = t.from, place = source, placeholder = t.pickSource,
                    icon = Icons.Filled.TripOrigin, onClick = { picking = 1 },
                )
                PlaceBox(
                    caption = t.to, place = destination, placeholder = t.pickDestination,
                    icon = Icons.Filled.LocationOn, onClick = { picking = 2 },
                )
            }
            Surface(
                modifier = Modifier.align(Alignment.CenterEnd).padding(end = 14.dp).size(44.dp),
                shape = CircleShape,
                color = MaterialTheme.colorScheme.primaryContainer,
                shadowElevation = 6.dp,
                onClick = { swapTurns++; onSwap() },
            ) {
                Box(contentAlignment = Alignment.Center) {
                    Icon(
                        Icons.Filled.SwapVert, contentDescription = t.swap,
                        tint = MaterialTheme.colorScheme.onPrimaryContainer,
                        modifier = Modifier.rotate(swapAngle),
                    )
                }
            }
        }

        // Live route map under the From/To fields (cab-app style): pins and
        // the joining line animate whenever a city is picked or swapped.
        val cs = MaterialTheme.colorScheme
        // Map grows as cities are chosen: compact before any pick,
        // taller with one city, largest once the route is complete.
        val targetMapHeight = when {
            source != null && destination != null -> 380.dp
            source != null || destination != null -> 300.dp
            else -> 230.dp
        }
        val mapHeight by animateDpAsState(targetMapHeight, animationSpec = tween(500), label = "routeMapHeight")
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .height(mapHeight)
                .clip(RoundedCornerShape(20.dp))
                .border(1.dp, cs.outlineVariant, RoundedCornerShape(20.dp))
                .background(cs.surfaceContainerLowest),
        ) {
            PlaceMapPreview(
                previewPlace = source ?: destination,
                otherPlace = if (source != null) destination else null,
                darkMap = darkMap,
                onDarkMapChange = { darkMap = it },
                interactive = false,
                showRouteLine = false,
                draggable = true,
                onMarkerDragEnd = { isFocus, latitude, longitude ->
                    if (isFocus) {
                        if (source != null) {
                            onSourcePicked(
                                source.copy(
                                    latitude = latitude,
                                    longitude = longitude,
                                    id = null,
                                    geocoderPlaceId = null,
                                )
                            )
                        } else {
                            destination?.let {
                                onDestinationPicked(
                                    it.copy(
                                        latitude = latitude,
                                        longitude = longitude,
                                        id = null,
                                        geocoderPlaceId = null,
                                    )
                                )
                            }
                        }
                    } else {
                        destination?.let {
                            onDestinationPicked(
                                it.copy(
                                    latitude = latitude,
                                    longitude = longitude,
                                    id = null,
                                    geocoderPlaceId = null,
                                )
                            )
                        }
                    }
                },
                label = when {
                    source != null && destination != null -> "${source.city} → ${destination.city}"
                    else -> (source ?: destination)?.label ?: t.tapCityForMap
                },
                modifier = Modifier.matchParentSize(),
            )
        }
    }

    if (picking != 0) {
        PlaceSearchScreen(
            initialActiveIsSource = picking == 1,
            sourcePlace = source,
            destinationPlace = destination,
            allPlaces = allPlaces,
            darkMap = darkMap,
            onDarkMapChange = { darkMap = it },
            onPlaceQueryChange = onPlaceQueryChange,
            onSaveAddress = onSaveAddress,
            onPicked = { place, isSource ->
                if (isSource) onSourcePicked(place) else onDestinationPicked(place)
                picking = 0
            },
            onDismiss = { picking = 0 },
        )
    }
}

@Composable
private fun PlaceBox(
    caption: String,
    place: Place?,
    placeholder: String,
    icon: ImageVector,
    onClick: () -> Unit,
) {
    val cs = MaterialTheme.colorScheme
    Surface(
        onClick = onClick,
        shape = MaterialTheme.shapes.large,
        color = cs.surfaceContainerLowest,
        border = BorderStroke(1.dp, if (place != null) cs.primary.copy(alpha = 0.55f) else cs.outlineVariant),
        shadowElevation = 2.dp,
        modifier = Modifier.fillMaxWidth().heightIn(min = 68.dp),
    ) {
        Row(
            modifier = Modifier.padding(start = 12.dp, end = 58.dp, top = 10.dp, bottom = 10.dp),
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
                Text(caption.uppercase(), style = MaterialTheme.typography.labelSmall, color = cs.primary)
                Text(
                    text = place?.title ?: placeholder,
                    style = MaterialTheme.typography.titleMedium,
                    color = if (place != null) cs.onSurface else cs.outline,
                    maxLines = 1, overflow = TextOverflow.Ellipsis,
                )
                if (place != null) {
                    Text(place.subtitle, style = MaterialTheme.typography.bodySmall, color = cs.secondary, maxLines = 1)
                }
            }
            Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, contentDescription = null, tint = cs.outline)
        }
    }
}

/**
 * Full-screen, Uber-style city picker:
 *
 * ```
 *  [<-]                              [map light/dark]
 *  (o)  From field (filled)
 *   ┆   To [ active search field  ]   <- rail dots + dashed connector
 *  [📍 Map] pill
 *  MAP — fills the rest of the screen to the bottom edge,
 *  zoomed out to India by default; flies to the active
 *  field's place when the field is switched.
 * ```
 *
 * Typing replaces the map area with a proper full-width results
 * dropdown (Uber-style rows); tapping a row picks that city for the
 * active field and closes — the Home route map then animates to it.
 * The Map pill clears the search and brings the map back.
 */
@Composable
private fun PlaceSearchScreen(
    initialActiveIsSource: Boolean,
    sourcePlace: Place?,
    destinationPlace: Place?,
    allPlaces: List<Place>,
    darkMap: Boolean,
    onDarkMapChange: (Boolean) -> Unit,
    onPlaceQueryChange: (String) -> Unit,
    onSaveAddress: suspend (AddressDraft) -> Result<Place>,
    onPicked: (Place, Boolean) -> Unit,
    onDismiss: () -> Unit,
) {
    val t = LocalStrings.current
    val cs = MaterialTheme.colorScheme
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var activeIsSource by rememberSaveable(initialActiveIsSource) { mutableStateOf(initialActiveIsSource) }
    var query by rememberSaveable { mutableStateOf("") }
    // Map is locked by default; explicit source/destination selection unlocks it.
    var selectingSource by remember { mutableStateOf<Boolean?>(null) }
    var confirmState by remember { mutableStateOf<AddressConfirmState?>(null) }
    var pendingTapPin by remember { mutableStateOf<Pair<Double, Double>?>(null) }
    var savingAddress by remember { mutableStateOf(false) }
    var saveError by remember { mutableStateOf<String?>(null) }
    var locationError by remember { mutableStateOf<String?>(null) }
    val focusRequester = remember { FocusRequester() }
    val listState = rememberLazyListState()

    fun switchField(toSource: Boolean) {
        if (toSource == activeIsSource) return
        activeIsSource = toSource
        selectingSource = null
        query = ""
    }

    fun startMapSelection(forSource: Boolean) {
        activeIsSource = forSource
        query = ""
        locationError = null
        selectingSource = forSource
    }

    fun openConfirmForMapPoint(forSource: Boolean, latitude: Double, longitude: Double) {
        val previous = if (forSource) sourcePlace else destinationPlace
        val previousCoords = previous?.let { PlaceCoordinates.coordsFor(it) }
        val nearby = previous != null && previousCoords != null &&
            haversineKm(previousCoords.latitude, previousCoords.longitude, latitude, longitude) <= 10.0
        pendingTapPin = latitude to longitude
        saveError = null
        confirmState = AddressConfirmState(
            isSource = forSource,
            addressLine1 = if (nearby) previous!!.addressLine else "",
            city = if (nearby) previous!!.city else "",
            state = if (nearby) previous!!.state else "",
            postalCode = if (nearby) previous!!.postalCode.orEmpty() else "",
            latitude = latitude,
            longitude = longitude,
            geocoderPlaceId = "",
            name = if (nearby) previous!!.name else null,
            fromMap = true,
        )
    }

    fun openConfirmForSuggestion(place: Place) {
        val geo = PlaceCoordinates.coordsFor(place)
        pendingTapPin = null
        saveError = null
        confirmState = AddressConfirmState(
            isSource = activeIsSource,
            addressLine1 = place.addressLine,
            city = place.city,
            state = place.state,
            postalCode = place.postalCode.orEmpty(),
            latitude = geo.latitude,
            longitude = geo.longitude,
            geocoderPlaceId = place.geocoderPlaceId.orEmpty(),
            name = place.name,
            fromMap = false,
        )
    }

    fun beginCurrentLocation() {
        locationError = null
        activeIsSource = true
        query = ""
        selectingSource = null
        fetchCurrentLocation(context) { result ->
            if (result == null) {
                locationError = t.locationUnavailable
            } else {
                openConfirmForMapPoint(true, result.first, result.second)
            }
        }
    }

    val locationPermissionLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { grants ->
        if (grants.values.any { it }) beginCurrentLocation()
        else locationError = t.locationUnavailable
    }

    fun useCurrentLocation() {
        locationError = null
        if (hasLocationPermission(context)) {
            beginCurrentLocation()
        } else {
            locationPermissionLauncher.launch(
                arrayOf(
                    Manifest.permission.ACCESS_FINE_LOCATION,
                    Manifest.permission.ACCESS_COARSE_LOCATION,
                )
            )
        }
    }

    val activePlace = if (activeIsSource) sourcePlace else destinationPlace
    val otherPlace = if (activeIsSource) destinationPlace else sourcePlace
    val results = remember(query, allPlaces) {
        if (query.isBlank()) {
            emptyList()
        } else {
            val q = query.trim()
            allPlaces.filter { place ->
                place.label.contains(q, ignoreCase = true) ||
                    place.addressLine.contains(q, ignoreCase = true)
            }.sortedBy {
                !it.title.startsWith(q, ignoreCase = true) &&
                    !it.city.startsWith(q, ignoreCase = true)
            }.take(60)
        }
    }

    LaunchedEffect(activeIsSource) {
        focusRequester.requestFocus()
        listState.scrollToItem(0)
    }
    LaunchedEffect(query) { onPlaceQueryChange(query) }

    Dialog(
        onDismissRequest = onDismiss,
        properties = DialogProperties(
            usePlatformDefaultWidth = false,
            dismissOnBackPress = true,
            dismissOnClickOutside = false,
        ),
    ) {
        Surface(modifier = Modifier.fillMaxSize(), color = cs.background) {
            Column(
                modifier = Modifier
                    .fillMaxSize()
                    .statusBarsPadding()
                    .imePadding()
                    .navigationBarsPadding(),
            ) {
                Row(modifier = Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    IconButton(onClick = onDismiss) {
                        Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = t.back)
                    }
                    Spacer(Modifier.weight(1f))
                    // Map light/dark switch (top corner, Uber "For me" spot).
                    IconButton(onClick = { onDarkMapChange(!darkMap) }) {
                        Icon(
                            if (darkMap) Icons.Filled.LightMode else Icons.Filled.DarkMode,
                            contentDescription = if (darkMap) t.themeLight else t.themeDark,
                        )
                    }
                }

                // Uber-style fields: dot rail with dashed connector on the
                // left, filled pickup field, outlined active drop field.
                Row(
                    modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp),
                ) {
                    Column(
                        modifier = Modifier.width(28.dp),
                        horizontalAlignment = Alignment.CenterHorizontally,
                    ) {
                        Spacer(Modifier.height(14.dp))
                        RailDot(icon = Icons.Filled.TripOrigin, tint = cs.primary)
                        Box(modifier = Modifier.width(28.dp).height(36.dp)) {
                            Canvas(modifier = Modifier.fillMaxSize()) {
                                drawLine(
                                    color = cs.outlineVariant,
                                    start = Offset(size.width / 2f, 0f),
                                    end = Offset(size.width / 2f, size.height),
                                    strokeWidth = 3f,
                                    pathEffect = PathEffect.dashPathEffect(floatArrayOf(7f, 7f)),
                                )
                            }
                        }
                        RailDot(icon = Icons.Filled.LocationOn, tint = cs.tertiary)
                        Spacer(Modifier.height(14.dp))
                    }
                    Spacer(Modifier.width(12.dp))
                    Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        PickerField(active = activeIsSource, onClick = { switchField(true) }) {
                            if (activeIsSource) {
                                SearchField(
                                    query = query,
                                    onQueryChange = { query = it.take(40) },
                                    placeholder = t.searchPlaces,
                                    focusRequester = focusRequester,
                                )
                            } else {
                                FieldText(
                                    text = sourcePlace?.label ?: t.pickSource,
                                    filled = sourcePlace != null,
                                )
                            }
                        }
                        PickerField(active = !activeIsSource, onClick = { switchField(false) }) {
                            if (!activeIsSource) {
                                SearchField(
                                    query = query,
                                    onQueryChange = { query = it.take(40) },
                                    placeholder = t.searchPlaces,
                                    focusRequester = focusRequester,
                                )
                            } else {
                                FieldText(
                                    text = destinationPlace?.label ?: t.pickDestination,
                                    filled = destinationPlace != null,
                                )
                            }
                        }
                    }
                }
                Spacer(Modifier.size(12.dp))

                // "Map" pill clears the search; current-location and
                // explicit map-selection controls mirror the web booking page.
                Row(
                    modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Surface(
                        shape = RoundedCornerShape(50),
                        color = cs.surfaceContainerLowest,
                        border = BorderStroke(1.dp, cs.outlineVariant),
                        shadowElevation = 2.dp,
                        onClick = { query = "" },
                    ) {
                        Row(
                            modifier = Modifier.padding(horizontal = 14.dp, vertical = 9.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Icon(
                                Icons.Filled.LocationOn, null,
                                tint = cs.primary, modifier = Modifier.size(18.dp),
                            )
                            Spacer(Modifier.width(6.dp))
                            Text(t.map, style = MaterialTheme.typography.labelLarge, color = cs.onSurface)
                        }
                    }
                    Surface(
                        shape = RoundedCornerShape(50),
                        color = cs.surfaceContainerLowest,
                        border = BorderStroke(1.dp, cs.outlineVariant),
                        shadowElevation = 2.dp,
                        onClick = { useCurrentLocation() },
                    ) {
                        Row(
                            modifier = Modifier.padding(horizontal = 14.dp, vertical = 9.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Icon(
                                Icons.Filled.MyLocation, null,
                                tint = cs.primary, modifier = Modifier.size(18.dp),
                            )
                            Spacer(Modifier.width(6.dp))
                            Text(t.useCurrentLocation, style = MaterialTheme.typography.labelLarge, color = cs.onSurface)
                        }
                    }
                }
                Spacer(Modifier.size(8.dp))
                Row(
                    modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    MapModeChip(
                        selected = selectingSource == true,
                        icon = Icons.Filled.TripOrigin,
                        label = t.selectSourceOnMap,
                        onClick = { startMapSelection(true) },
                        modifier = Modifier.weight(1f),
                    )
                    MapModeChip(
                        selected = selectingSource == false,
                        icon = Icons.Filled.LocationOn,
                        label = t.selectDestinationOnMap,
                        onClick = { startMapSelection(false) },
                        modifier = Modifier.weight(1f),
                    )
                }
                Spacer(Modifier.size(12.dp))

                if (query.isBlank()) {
                    // Map fills the rest of the screen to the bottom edge,
                    // zoomed out to India until a place is set, then framed
                    // on the active field's place (animated on switch).
                    // Locked (pan/zoom/tap disabled) until a map-selection
                    // button unlocks it, matching the web booking page.
                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .weight(1f)
                            .clip(RoundedCornerShape(topStart = 24.dp, topEnd = 24.dp))
                            .background(cs.surfaceContainerLowest),
                    ) {
                        PlaceMapPreview(
                            previewPlace = activePlace,
                            otherPlace = otherPlace,
                            darkMap = darkMap,
                            onDarkMapChange = null,
                            interactive = selectingSource != null,
                            onMapTap = selectingSource?.let { forSource ->
                                { latitude: Double, longitude: Double ->
                                    selectingSource = null
                                    openConfirmForMapPoint(forSource, latitude, longitude)
                                }
                            },
                            tapPin = pendingTapPin,
                            label = null,
                            showZoomControls = false,
                            modifier = Modifier.matchParentSize(),
                        )
                        val mapNotice = locationError ?: when (selectingSource) {
                            null -> t.mapLocked
                            else -> t.mapSelectHint
                        }
                        Surface(
                            shape = RoundedCornerShape(50),
                            color = cs.surfaceContainer.copy(alpha = 0.92f),
                            shadowElevation = 4.dp,
                            modifier = Modifier.padding(12.dp).align(Alignment.TopCenter),
                        ) {
                            Text(
                                mapNotice,
                                style = MaterialTheme.typography.labelMedium,
                                color = if (locationError != null) cs.error else cs.onSurface,
                                maxLines = 2,
                                modifier = Modifier.padding(horizontal = 12.dp, vertical = 6.dp),
                            )
                        }
                    }
                } else if (results.isEmpty()) {
                    Box(modifier = Modifier.weight(1f).fillMaxWidth(), contentAlignment = Alignment.Center) {
                        Text(
                            t.noPlaceFound,
                            style = MaterialTheme.typography.bodyMedium,
                            color = cs.outline,
                        )
                    }
                } else {
                    // Proper Uber-style dropdown: full-width rows directly
                    // under the fields, dashed dividers, tap = pick.
                    LazyColumn(
                        state = listState,
                        modifier = Modifier.weight(1f).fillMaxWidth(),
                    ) {
                        items(
                            results,
                            key = {
                                listOf(
                                    it.id.orEmpty(),
                                    it.geocoderPlaceId.orEmpty(),
                                    it.label,
                                    it.latitude,
                                    it.longitude,
                                ).joinToString("|")
                            },
                        ) { place ->
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .clickable {
                                        if (place.isSaved) {
                                            onPicked(place, activeIsSource)
                                        } else {
                                            openConfirmForSuggestion(place)
                                        }
                                    }
                                    .padding(horizontal = 20.dp, vertical = 14.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Icon(
                                    if (activeIsSource) Icons.Filled.TripOrigin else Icons.Filled.LocationOn,
                                    contentDescription = null,
                                    tint = cs.primary,
                                    modifier = Modifier.size(24.dp),
                                )
                                Spacer(Modifier.width(16.dp))
                                Column(modifier = Modifier.weight(1f)) {
                                    Row(verticalAlignment = Alignment.CenterVertically) {
                                        Text(
                                            place.title,
                                            style = MaterialTheme.typography.titleMedium,
                                            maxLines = 1,
                                            overflow = TextOverflow.Ellipsis,
                                            modifier = Modifier.weight(1f, fill = false),
                                        )
                                        if (!place.isSaved) {
                                            Spacer(Modifier.width(8.dp))
                                            Surface(
                                                shape = RoundedCornerShape(50),
                                                color = cs.secondaryContainer,
                                            ) {
                                                Text(
                                                    t.providerSuggestion,
                                                    style = MaterialTheme.typography.labelSmall,
                                                    color = cs.onSecondaryContainer,
                                                    modifier = Modifier.padding(horizontal = 8.dp, vertical = 2.dp),
                                                )
                                            }
                                        }
                                    }
                                    Text(place.subtitle, style = MaterialTheme.typography.bodySmall, color = cs.secondary, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                }
                            }
                            Box(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .padding(horizontal = 20.dp)
                                    .height(1.dp),
                            ) {
                                Canvas(modifier = Modifier.fillMaxSize()) {
                                    drawLine(
                                        color = cs.outlineVariant.copy(alpha = 0.7f),
                                        start = Offset(0f, size.height / 2f),
                                        end = Offset(size.width, size.height / 2f),
                                        strokeWidth = 1.5f,
                                        pathEffect = PathEffect.dashPathEffect(floatArrayOf(8f, 8f)),
                                    )
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    confirmState?.let { confirm ->
        AddressConfirmDialog(
            initial = confirm,
            saving = savingAddress,
            error = saveError,
            onDismiss = {
                if (!savingAddress) {
                    confirmState = null
                    pendingTapPin = null
                    saveError = null
                }
            },
            onConfirm = { draft ->
                savingAddress = true
                saveError = null
                scope.launch {
                    val result = onSaveAddress(draft)
                    savingAddress = false
                    result.onSuccess { saved ->
                        confirmState = null
                        pendingTapPin = null
                        onPicked(saved, confirm.isSource)
                    }.onFailure {
                        saveError = t.errSaveAddress
                    }
                }
            },
        )
    }
}

@Composable
private fun RailDot(icon: ImageVector, tint: androidx.compose.ui.graphics.Color) {
    val cs = MaterialTheme.colorScheme
    Box(
        modifier = Modifier.size(28.dp).background(cs.surfaceContainer, CircleShape),
        contentAlignment = Alignment.Center,
    ) {
        Icon(icon, contentDescription = null, tint = tint, modifier = Modifier.size(16.dp))
    }
}

/** Inactive Uber-style field: filled surface, same 56dp height as the active search field. */
@Composable
private fun PickerField(active: Boolean, onClick: () -> Unit, content: @Composable () -> Unit) {
    val cs = MaterialTheme.colorScheme
    if (active) {
        content()
    } else {
        Surface(
            shape = RoundedCornerShape(12.dp),
            color = cs.surfaceContainer,
            modifier = Modifier.fillMaxWidth().height(56.dp).clickable { onClick() },
        ) {
            Box(modifier = Modifier.fillMaxSize().padding(horizontal = 14.dp), contentAlignment = Alignment.CenterStart) {
                content()
            }
        }
    }
}

@Composable
private fun SearchField(
    query: String,
    onQueryChange: (String) -> Unit,
    placeholder: String,
    focusRequester: FocusRequester,
) {
    OutlinedTextField(
        value = query,
        onValueChange = onQueryChange,
        modifier = Modifier.fillMaxWidth().height(56.dp).focusRequester(focusRequester),
        singleLine = true,
        placeholder = { Text(placeholder) },
        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
        colors = partLoadFieldColors(),
        shape = RoundedCornerShape(12.dp),
    )
}

@Composable
private fun FieldText(text: String, filled: Boolean) {
    val cs = MaterialTheme.colorScheme
    Text(
        text,
        style = MaterialTheme.typography.titleMedium,
        color = if (filled) cs.onSurface else cs.outline,
        maxLines = 1,
        overflow = TextOverflow.Ellipsis,
    )
}

@Composable
private fun MapModeChip(
    selected: Boolean,
    icon: ImageVector,
    label: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val cs = MaterialTheme.colorScheme
    Surface(
        onClick = onClick,
        shape = RoundedCornerShape(12.dp),
        color = if (selected) cs.primaryContainer.copy(alpha = 0.4f) else cs.surfaceContainerLowest,
        border = BorderStroke(1.dp, if (selected) cs.primary else cs.outlineVariant),
        modifier = modifier,
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 9.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Icon(icon, null, tint = cs.primary, modifier = Modifier.size(16.dp))
            Spacer(Modifier.width(6.dp))
            Text(
                label,
                style = MaterialTheme.typography.labelMedium,
                color = cs.onSurface,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
        }
    }
}

private data class AddressConfirmState(
    val isSource: Boolean,
    val addressLine1: String,
    val city: String,
    val state: String,
    val postalCode: String,
    val latitude: Double,
    val longitude: Double,
    val geocoderPlaceId: String,
    val name: String?,
    val fromMap: Boolean,
)

@Composable
private fun AddressConfirmDialog(
    initial: AddressConfirmState,
    saving: Boolean,
    error: String?,
    onDismiss: () -> Unit,
    onConfirm: (AddressDraft) -> Unit,
) {
    val t = LocalStrings.current
    val cs = MaterialTheme.colorScheme
    var addressLine1 by remember(initial) { mutableStateOf(initial.addressLine1) }
    var city by remember(initial) { mutableStateOf(initial.city) }
    var state by remember(initial) { mutableStateOf(initial.state) }
    var postalCode by remember(initial) { mutableStateOf(initial.postalCode) }
    val canSave = !saving &&
        addressLine1.isNotBlank() &&
        city.isNotBlank() &&
        state.isNotBlank() &&
        postalCode.isNotBlank()
    Dialog(
        onDismissRequest = onDismiss,
        properties = DialogProperties(
            dismissOnBackPress = !saving,
            dismissOnClickOutside = false,
        ),
    ) {
        Surface(
            shape = RoundedCornerShape(20.dp),
            color = cs.surfaceContainerLowest,
            tonalElevation = 6.dp,
            modifier = Modifier.fillMaxWidth(),
        ) {
            Column(
                modifier = Modifier.padding(20.dp).imePadding(),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                Text(t.confirmAddressTitle, style = MaterialTheme.typography.titleLarge)
                OutlinedTextField(
                    value = addressLine1,
                    onValueChange = { addressLine1 = it.take(255) },
                    label = { Text(t.addressLine) },
                    singleLine = true,
                    colors = partLoadFieldColors(),
                    modifier = Modifier.fillMaxWidth(),
                )
                OutlinedTextField(
                    value = city,
                    onValueChange = { city = it.take(100) },
                    label = { Text(t.city) },
                    singleLine = true,
                    colors = partLoadFieldColors(),
                    modifier = Modifier.fillMaxWidth(),
                )
                OutlinedTextField(
                    value = state,
                    onValueChange = { state = it.take(100) },
                    label = { Text(t.state) },
                    singleLine = true,
                    colors = partLoadFieldColors(),
                    modifier = Modifier.fillMaxWidth(),
                )
                OutlinedTextField(
                    value = postalCode,
                    onValueChange = { postalCode = it.take(20) },
                    label = { Text(t.postalCode) },
                    singleLine = true,
                    colors = partLoadFieldColors(),
                    modifier = Modifier.fillMaxWidth(),
                )
                if (error != null) {
                    Text(error, style = MaterialTheme.typography.bodySmall, color = cs.error)
                }
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.End,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    TextButton(onClick = onDismiss, enabled = !saving) { Text(t.cancel) }
                    Spacer(Modifier.width(8.dp))
                    Button(
                        onClick = {
                            onConfirm(
                                AddressDraft(
                                    addressLine1 = addressLine1.trim(),
                                    city = city.trim(),
                                    state = state.trim(),
                                    postalCode = postalCode.trim(),
                                    latitude = initial.latitude,
                                    longitude = initial.longitude,
                                    geocoderPlaceId = initial.geocoderPlaceId,
                                    name = initial.name,
                                )
                            )
                        },
                        enabled = canSave,
                    ) {
                        if (saving) {
                            CircularProgressIndicator(modifier = Modifier.size(16.dp), strokeWidth = 2.dp)
                            Spacer(Modifier.width(8.dp))
                        }
                        Text(t.confirm)
                    }
                }
            }
        }
    }
}

private fun haversineKm(lat1: Double, lon1: Double, lat2: Double, lon2: Double): Double {
    val earthRadiusKm = 6371.0
    val dLat = Math.toRadians(lat2 - lat1)
    val dLon = Math.toRadians(lon2 - lon1)
    val a = sin(dLat / 2) * sin(dLat / 2) +
        cos(Math.toRadians(lat1)) * cos(Math.toRadians(lat2)) *
        sin(dLon / 2) * sin(dLon / 2)
    return earthRadiusKm * 2 * atan2(sqrt(a), sqrt(1 - a))
}

private fun hasLocationPermission(context: Context): Boolean {
    val fine = ContextCompat.checkSelfPermission(context, Manifest.permission.ACCESS_FINE_LOCATION)
    val coarse = ContextCompat.checkSelfPermission(context, Manifest.permission.ACCESS_COARSE_LOCATION)
    return fine == PackageManager.PERMISSION_GRANTED || coarse == PackageManager.PERMISSION_GRANTED
}

@SuppressLint("MissingPermission")
private fun fetchCurrentLocation(context: Context, onResult: (Pair<Double, Double>?) -> Unit) {
    val manager = context.getSystemService(Context.LOCATION_SERVICE) as? LocationManager
    if (manager == null) {
        onResult(null)
        return
    }
    val providers = listOf(
        LocationManager.GPS_PROVIDER,
        LocationManager.NETWORK_PROVIDER,
        LocationManager.PASSIVE_PROVIDER,
    )
    val lastKnown = providers.mapNotNull { provider ->
        runCatching { manager.getLastKnownLocation(provider) }.getOrNull()
    }.maxByOrNull { it.time }
    if (lastKnown != null) {
        onResult(lastKnown.latitude to lastKnown.longitude)
        return
    }
    val provider = providers.firstOrNull { providerName ->
        runCatching { manager.isProviderEnabled(providerName) }.getOrDefault(false)
    }
    if (provider == null) {
        onResult(null)
        return
    }
    val handler = Handler(Looper.getMainLooper())
    var delivered = false
    var activeListener: LocationListener? = null
    fun finish(result: Pair<Double, Double>?) {
        if (delivered) return
        delivered = true
        activeListener?.let { listener -> runCatching { manager.removeUpdates(listener) } }
        onResult(result)
    }
    val listener = object : LocationListener {
        override fun onLocationChanged(location: Location) {
            finish(location.latitude to location.longitude)
        }

        @Deprecated("Deprecated in Java")
        override fun onStatusChanged(provider: String?, status: Int, extras: Bundle?) = Unit

        override fun onProviderEnabled(provider: String) = Unit

        override fun onProviderDisabled(provider: String) {
            finish(null)
        }
    }
    activeListener = listener
    handler.postDelayed({ finish(null) }, 10_000L)
    val started = runCatching {
        manager.requestSingleUpdate(provider, listener, Looper.getMainLooper())
    }.isSuccess
    if (!started) finish(null)
}
