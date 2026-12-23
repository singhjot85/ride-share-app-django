package com.partload.driver.ui.home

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
import androidx.compose.material.icons.filled.SwapVert
import androidx.compose.material.icons.filled.TripOrigin
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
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
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import com.partload.driver.domain.Place
import com.partload.driver.ui.components.partLoadFieldColors
import com.partload.driver.ui.i18n.LocalStrings

@Composable
fun RoutePicker(
    source: Place?,
    destination: Place?,
    allPlaces: List<Place>,
    onSourcePicked: (Place) -> Unit,
    onDestinationPicked: (Place) -> Unit,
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
                            onSourcePicked(source.copy(latitude = latitude, longitude = longitude))
                        } else {
                            destination?.let { onDestinationPicked(it.copy(latitude = latitude, longitude = longitude)) }
                        }
                    } else {
                        destination?.let { onDestinationPicked(it.copy(latitude = latitude, longitude = longitude)) }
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
                    text = place?.city ?: placeholder,
                    style = MaterialTheme.typography.titleMedium,
                    color = if (place != null) cs.onSurface else cs.outline,
                    maxLines = 1, overflow = TextOverflow.Ellipsis,
                )
                if (place != null) {
                    Text(place.state, style = MaterialTheme.typography.bodySmall, color = cs.secondary, maxLines = 1)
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
    onPicked: (Place, Boolean) -> Unit,
    onDismiss: () -> Unit,
) {
    val t = LocalStrings.current
    val cs = MaterialTheme.colorScheme
    var activeIsSource by rememberSaveable(initialActiveIsSource) { mutableStateOf(initialActiveIsSource) }
    var query by rememberSaveable { mutableStateOf("") }
    val focusRequester = remember { FocusRequester() }
    val listState = rememberLazyListState()

    fun switchField(toSource: Boolean) {
        if (toSource == activeIsSource) return
        activeIsSource = toSource
        query = ""
    }

    val activePlace = if (activeIsSource) sourcePlace else destinationPlace
    val otherPlace = if (activeIsSource) destinationPlace else sourcePlace
    val results = remember(query, allPlaces) {
        if (query.isBlank()) {
            emptyList()
        } else {
            val q = query.trim()
            allPlaces.filter { it.city.contains(q, ignoreCase = true) }
                .sortedBy { !it.city.startsWith(q, ignoreCase = true) }
                .take(60)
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

                // "Map" pill (Uber-style): clears the search and shows the map.
                Surface(
                    shape = RoundedCornerShape(50),
                    color = cs.surfaceContainerLowest,
                    border = BorderStroke(1.dp, cs.outlineVariant),
                    shadowElevation = 2.dp,
                    onClick = { query = "" },
                    modifier = Modifier.padding(horizontal = 16.dp),
                ) {
                    Row(
                        modifier = Modifier.padding(horizontal = 16.dp, vertical = 9.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Icon(
                            Icons.Filled.LocationOn, null,
                            tint = cs.primary, modifier = Modifier.size(18.dp),
                        )
                        Spacer(Modifier.width(8.dp))
                        Text(t.map, style = MaterialTheme.typography.labelLarge, color = cs.onSurface)
                    }
                }
                Spacer(Modifier.size(12.dp))

                if (query.isBlank()) {
                    // Map fills the rest of the screen to the bottom edge,
                    // zoomed out to India until a place is set, then framed
                    // on the active field's place (animated on switch).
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
                            interactive = true,
                            label = null,
                            showZoomControls = false,
                            modifier = Modifier.matchParentSize(),
                        )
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
                        items(results, key = { it.label }) { place ->
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .clickable { onPicked(place, activeIsSource) }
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
                                    Text(place.city, style = MaterialTheme.typography.titleMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                    Text(place.state, style = MaterialTheme.typography.bodySmall, color = cs.secondary, maxLines = 1, overflow = TextOverflow.Ellipsis)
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
