package com.partload.driver.ui.home

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.LocationOn
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.SwapVert
import androidx.compose.material.icons.filled.TripOrigin
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.partload.driver.domain.Place
import com.partload.driver.ui.components.PartLoadButton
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
    modifier: Modifier = Modifier,
) {
    val t = LocalStrings.current
    var picking by rememberSaveable { mutableStateOf(0) }
    var swapTurns by remember { mutableStateOf(0) }
    val swapAngle by animateFloatAsState(swapTurns * 180f, tween(350), label = "swap")

    Box(modifier = modifier.fillMaxWidth()) {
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

    if (picking != 0) {
        PlaceSearchSheet(
            title = if (picking == 1) t.pickSource else t.pickDestination,
            allPlaces = allPlaces,
            initialPlace = if (picking == 1) source else destination,
            otherPlace = if (picking == 1) destination else source,
            onPicked = { place ->
                if (picking == 1) onSourcePicked(place) else onDestinationPicked(place)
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

private val PopularCities = listOf(
    "Delhi", "Mumbai", "Ludhiana", "Jaipur", "Ahmedabad", "Chandigarh",
    "Kolkata", "Chennai", "Bengaluru", "Hyderabad", "Pune", "Amritsar",
)

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun PlaceSearchSheet(
    title: String,
    allPlaces: List<Place>,
    initialPlace: Place?,
    otherPlace: Place?,
    onPicked: (Place) -> Unit,
    onDismiss: () -> Unit,
) {
    val t = LocalStrings.current
    val cs = MaterialTheme.colorScheme
    var query by rememberSaveable { mutableStateOf("") }
    var previewPlace by remember(initialPlace) { mutableStateOf(initialPlace) }
    val results = remember(query, allPlaces) {
        if (query.isBlank()) {
            PopularCities.mapNotNull { name -> allPlaces.firstOrNull { it.city.equals(name, ignoreCase = true) } }
        } else {
            val q = query.trim()
            allPlaces.filter { it.city.contains(q, ignoreCase = true) }
                .sortedBy { !it.city.startsWith(q, ignoreCase = true) }
                .take(60)
        }
    }

    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
        containerColor = MaterialTheme.colorScheme.surfaceContainerLow,
    ) {
        Column(
            modifier = Modifier
                .fillMaxHeight(0.9f)
                .imePadding()
                .navigationBarsPadding()
                .padding(horizontal = 16.dp),
        ) {
            Text(title, style = MaterialTheme.typography.headlineSmall)
            Spacer(Modifier.size(12.dp))
            OutlinedTextField(
                value = query,
                onValueChange = { query = it.take(40) },
                modifier = Modifier.fillMaxWidth(),
                singleLine = true,
                placeholder = { Text(t.searchPlaces) },
                leadingIcon = { Icon(Icons.Filled.Search, contentDescription = null) },
                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
                colors = partLoadFieldColors(),
                shape = MaterialTheme.shapes.small,
            )
            Spacer(Modifier.size(12.dp))
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(232.dp)
                    .clip(RoundedCornerShape(16.dp))
                    .border(1.dp, cs.outlineVariant, RoundedCornerShape(16.dp))
                    .background(cs.surfaceContainerLowest),
            ) {
                PlaceMapPreview(
                    previewPlace = previewPlace,
                    otherPlace = otherPlace,
                    modifier = Modifier.matchParentSize(),
                )
                Surface(
                    shape = RoundedCornerShape(50),
                    color = cs.primaryContainer,
                    modifier = Modifier.padding(10.dp).align(Alignment.TopStart),
                ) {
                    Row(
                        modifier = Modifier.padding(horizontal = 12.dp, vertical = 6.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Icon(
                            Icons.Filled.LocationOn, null,
                            tint = cs.onPrimaryContainer, modifier = Modifier.size(15.dp),
                        )
                        Spacer(Modifier.width(6.dp))
                        Text(
                            previewPlace?.label ?: t.tapCityForMap,
                            style = MaterialTheme.typography.labelMedium, color = cs.onPrimaryContainer,
                            maxLines = 1, overflow = TextOverflow.Ellipsis,
                        )
                    }
                }
            }
            Spacer(Modifier.size(8.dp))
            if (results.isEmpty()) {
                Text(
                    t.noPlaceFound,
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.outline,
                    modifier = Modifier.padding(vertical = 24.dp),
                )
            } else {
                LazyColumn(modifier = Modifier.weight(1f)) {
                    items(results, key = { it.label }) { place ->
                        val selected = place == previewPlace
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(12.dp))
                                .background(if (selected) cs.primaryContainer.copy(alpha = 0.18f) else androidx.compose.ui.graphics.Color.Transparent)
                                .clickable { previewPlace = place }
                                .padding(horizontal = 10.dp, vertical = 9.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Column(modifier = Modifier.weight(1f)) {
                                Text(place.city, style = MaterialTheme.typography.titleMedium)
                                Text(place.state, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.secondary)
                            }
                            if (selected) {
                                Icon(Icons.Filled.Check, contentDescription = null, tint = MaterialTheme.colorScheme.primary)
                            }
                        }
                        HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.5f))
                    }
                }
            }
            Spacer(Modifier.size(12.dp))
            PartLoadButton(
                onClick = { previewPlace?.let(onPicked) },
                enabled = previewPlace != null,
                modifier = Modifier.fillMaxWidth(),
            ) {
                Text(
                    if (previewPlace != null) "${t.selectPlace} · ${previewPlace!!.city}" else t.selectPlace
                )
            }
            Spacer(Modifier.size(12.dp))
        }
    }
}
