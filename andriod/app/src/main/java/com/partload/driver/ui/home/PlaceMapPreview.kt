@file:Suppress("DEPRECATION")

package com.partload.driver.ui.home

import android.graphics.Bitmap
import android.graphics.PointF
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Path
import android.os.Bundle
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.DarkMode
import androidx.compose.material.icons.filled.LightMode
import androidx.compose.material.icons.filled.LocationOn
import androidx.compose.material.icons.filled.Remove
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.runtime.withFrameMillis
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.input.pointer.changedToUp
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.partload.driver.data.transit.PlaceCoordinates
import com.partload.driver.domain.Place
import com.partload.driver.ui.i18n.LocalStrings
import org.maplibre.android.annotations.IconFactory
import org.maplibre.android.annotations.Marker
import org.maplibre.android.annotations.MarkerOptions
import org.maplibre.android.camera.CameraPosition
import org.maplibre.android.camera.CameraUpdateFactory
import org.maplibre.android.geometry.LatLng
import org.maplibre.android.geometry.LatLngBounds
import org.maplibre.android.maps.MapLibreMap
import org.maplibre.android.maps.MapLibreMapOptions
import org.maplibre.android.maps.MapView
import org.maplibre.android.style.layers.LineLayer
import org.maplibre.android.style.layers.PropertyFactory
import org.maplibre.android.style.sources.GeoJsonSource
import org.maplibre.geojson.Feature
import org.maplibre.geojson.FeatureCollection
import org.maplibre.geojson.LineString
import org.maplibre.geojson.Point

/** Carto light basemap (default) and dark basemap (toggle). */
private const val MAP_STYLE_LIGHT_URL = "https://basemaps.cartocdn.com/gl/positron-gl-style/style.json"
private const val MAP_STYLE_DARK_URL = "https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json"
private const val COLOR_FOCUS = "#F97316"
private const val COLOR_OTHER = "#00B07A"
private const val COLOR_ROUTE = "#F97316"
private const val SOURCE_ROUTE = "partload-route-source"
private const val LAYER_ROUTE_CASING = "partload-route-casing"
private const val LAYER_ROUTE_LINE = "partload-route-line"
private const val CAMERA_ANIM_MS = 1400

/**
 * Cab-app style map preview: light basemap by default with a floating
 * dark/light toggle, zoom buttons, a labelled focus pin, the other place
 * pinned, and a highlighted line joining the two when both are known.
 *
 * [previewPlace] is the highlighted (orange) pin, [otherPlace] the green
 * one. Tapping a city in the picker moves [previewPlace], which animates
 * the camera to it (or frames both places when both are set).
 */
@Composable
fun PlaceMapPreview(
    previewPlace: Place?,
    otherPlace: Place?,
    modifier: Modifier = Modifier,
    darkMap: Boolean = false,
    onDarkMapChange: ((Boolean) -> Unit)? = null,
    interactive: Boolean = false,
    label: String? = null,
    showZoomControls: Boolean = true,
    routeGeometry: List<Pair<Double, Double>> = emptyList(),
    showRouteLine: Boolean = true,
    draggable: Boolean = false,
    onMarkerDragEnd: ((isFocus: Boolean, latitude: Double, longitude: Double) -> Unit)? = null,
    onMapTap: ((latitude: Double, longitude: Double) -> Unit)? = null,
    tapPin: Pair<Double, Double>? = null,
) {
    val context = LocalContext.current
    val t = LocalStrings.current
    val cs = MaterialTheme.colorScheme
    val density = LocalDensity.current
    var map by remember { mutableStateOf<MapLibreMap?>(null) }
    var styleGen by remember { mutableIntStateOf(0) }
    var focusMarker by remember { mutableStateOf<Marker?>(null) }
    var otherMarker by remember { mutableStateOf<Marker?>(null) }
    val onDragEndState = rememberUpdatedState(onMarkerDragEnd)
    val onMapTapState = rememberUpdatedState(onMapTap)
    var lastFramedKey by remember { mutableStateOf<String?>(null) }
    val markers = remember { mutableListOf<Marker>() }
    val focusIcon = remember(context) { pinIcon(context, COLOR_FOCUS) }
    val otherIcon = remember(context) { pinIcon(context, COLOR_OTHER) }
    val boundsPaddingPx = remember(density) { with(density) { 76.dp.roundToPx() } }
    val placesKey = buildString {
        append(previewPlace?.label.orEmpty()).append('|')
        append(previewPlace?.latitude).append(',').append(previewPlace?.longitude).append('|')
        append(otherPlace?.label.orEmpty()).append('|')
        append(otherPlace?.latitude).append(',').append(otherPlace?.longitude)
    }

    fun latLngOf(place: Place): LatLng {
        val geo = PlaceCoordinates.coordsFor(place)
        return LatLng(geo.latitude, geo.longitude)
    }

    val mapView = remember(context) {
        val initial = previewPlace ?: otherPlace
        val target = initial?.let { latLngOf(it) } ?: LatLng(21.0, 78.0)
        val zoom = initial?.let { PlaceCoordinates.mapZoom(it.city, it.state) } ?: 4.0
        val options = MapLibreMapOptions.createFromAttributes(context)
            .camera(CameraPosition.Builder().target(target).zoom(zoom).build())
            .logoEnabled(true)
            .attributionEnabled(true)
            .compassEnabled(false)
            .minZoomPreference(3.0)
            .maxZoomPreference(18.0)
        MapView(context, options).apply {
            onCreate(Bundle.EMPTY)
            getMapAsync { readyMap ->
                readyMap.addOnMapClickListener { latLng ->
                    val callback = onMapTapState.value
                    if (callback != null) {
                        callback(latLng.latitude, latLng.longitude)
                        true
                    } else {
                        false
                    }
                }
                map = readyMap
            }
        }
    }

    // Map stays locked (pan/zoom disabled) outside explicit selection mode,
    // matching the web booking page's lockRouteMap/selectOnMap behaviour.
    LaunchedEffect(map, interactive) {
        val readyMap = map ?: return@LaunchedEffect
        val gesturesEnabled = interactive
        readyMap.uiSettings.apply {
            setCompassEnabled(interactive)
            setRotateGesturesEnabled(false)
            setTiltGesturesEnabled(false)
            setScrollGesturesEnabled(gesturesEnabled)
            setZoomGesturesEnabled(gesturesEnabled)
            setDoubleTapGesturesEnabled(gesturesEnabled)
            setQuickZoomGesturesEnabled(gesturesEnabled)
        }
    }

    // (Re)load the basemap whenever the light/dark choice changes. Markers
    // and the route line drawn on the old style are re-added by the render
    // effect below once the new style reports loaded.
    LaunchedEffect(map, darkMap) {
        val readyMap = map ?: return@LaunchedEffect
        focusMarker = null
        readyMap.setStyle(if (darkMap) MAP_STYLE_DARK_URL else MAP_STYLE_LIGHT_URL) {
            styleGen++
        }
    }

    LaunchedEffect(map, styleGen, placesKey, routeGeometry, tapPin) {
        val readyMap = map ?: return@LaunchedEffect
        if (styleGen == 0) return@LaunchedEffect
        val style = readyMap.style ?: return@LaunchedEffect

        markers.forEach { runCatching { readyMap.removeMarker(it) } }
        markers.clear()
        focusMarker = null
        otherMarker = null
        runCatching { style.getLayer(LAYER_ROUTE_LINE)?.let { style.removeLayer(it) } }
        runCatching { style.getLayer(LAYER_ROUTE_CASING)?.let { style.removeLayer(it) } }
        runCatching { style.getSource(SOURCE_ROUTE)?.let { style.removeSource(it) } }

        val focusLatLng = previewPlace?.let { latLngOf(it) }
        val otherLatLng = otherPlace?.let { latLngOf(it) }

        // Route line: backend geometry when supplied, otherwise the
        // straight line between the two places (casing + line).
        val linePoints: List<LatLng> = when {
            !showRouteLine -> emptyList()
            routeGeometry.size >= 2 -> routeGeometry.map { LatLng(it.first, it.second) }
            focusLatLng != null && otherLatLng != null -> listOf(otherLatLng, focusLatLng)
            else -> emptyList()
        }
        if (linePoints.size >= 2) {
            runCatching {
                val line = LineString.fromLngLats(linePoints.map { Point.fromLngLat(it.longitude, it.latitude) })
                val source = GeoJsonSource(
                    SOURCE_ROUTE,
                    FeatureCollection.fromFeatures(listOf(Feature.fromGeometry(line))),
                )
                style.addSource(source)
                style.addLayer(
                    LineLayer(LAYER_ROUTE_CASING, SOURCE_ROUTE).withProperties(
                        PropertyFactory.lineCap("round"),
                        PropertyFactory.lineJoin("round"),
                        PropertyFactory.lineWidth(10f),
                        PropertyFactory.lineColor(android.graphics.Color.WHITE),
                        PropertyFactory.lineOpacity(0.85f),
                    ),
                )
                style.addLayer(
                    LineLayer(LAYER_ROUTE_LINE, SOURCE_ROUTE).withProperties(
                        PropertyFactory.lineCap("round"),
                        PropertyFactory.lineJoin("round"),
                        PropertyFactory.lineWidth(5.5f),
                        PropertyFactory.lineColor(android.graphics.Color.parseColor(COLOR_ROUTE)),
                        PropertyFactory.lineOpacity(0.95f),
                    ),
                )
            }
        }

        otherPlace?.let { place ->
            val marker = readyMap.addMarker(
                MarkerOptions()
                    .position(otherLatLng!!)
                    .title(place.label)
                    .icon(otherIcon),
            )
            markers += marker
            otherMarker = marker
        }
        previewPlace?.let { place ->
            val marker = readyMap.addMarker(
                MarkerOptions()
                    .position(focusLatLng!!)
                    .title(place.label)
                    .icon(focusIcon),
            )
            markers += marker
            focusMarker = marker
        }
        tapPin?.let { (latitude, longitude) ->
            val marker = readyMap.addMarker(
                MarkerOptions()
                    .position(LatLng(latitude, longitude))
                    .icon(focusIcon),
            )
            markers += marker
        }

        // Camera: first frame just establishes position; later place or
        // route changes fly there (single city zoom, or fit pins + line).
        val frameKey = "$placesKey|${routeGeometry.size}|${routeGeometry.hashCode()}"
        val shouldAnimate = lastFramedKey != null && lastFramedKey != frameKey
        lastFramedKey = frameKey
        when {
            focusLatLng != null && otherLatLng != null -> {
                val bounds = LatLngBounds.Builder()
                    .include(focusLatLng)
                    .include(otherLatLng)
                    .apply { routeGeometry.forEach { include(LatLng(it.first, it.second)) } }
                    .build()
                val update = CameraUpdateFactory.newLatLngBounds(
                    bounds,
                    boundsPaddingPx,
                    boundsPaddingPx,
                    boundsPaddingPx,
                    boundsPaddingPx,
                )
                if (shouldAnimate) readyMap.animateCamera(update, CAMERA_ANIM_MS) else readyMap.moveCamera(update)
            }
            previewPlace != null -> {
                val update = CameraUpdateFactory.newLatLngZoom(
                    focusLatLng!!,
                    PlaceCoordinates.mapZoom(previewPlace.city, previewPlace.state),
                )
                if (shouldAnimate) readyMap.animateCamera(update, CAMERA_ANIM_MS) else readyMap.moveCamera(update)
            }
            otherPlace != null -> {
                readyMap.moveCamera(CameraUpdateFactory.newLatLng(otherLatLng!!))
            }
        }
    }

    // Little "drop-in" bounce for the focus pin whenever it (re)appears.
    LaunchedEffect(focusMarker) {
        val marker = focusMarker ?: return@LaunchedEffect
        var startMs = -1L
        while (true) {
            val t01 = withFrameMillis { frame ->
                if (startMs < 0L) startMs = frame
                ((frame - startMs) / 550f).coerceIn(0f, 1f)
            }
            val eased = 1f - (1f - t01) * (1f - t01)
            val scale = 1.3f - 0.3f * eased
            runCatching { marker.icon = pinIcon(context, COLOR_FOCUS, scale) }
            if (t01 >= 1f) break
        }
    }

    val lifecycleOwner = LocalLifecycleOwner.current
    DisposableEffect(mapView, lifecycleOwner) {
        val observer = LifecycleEventObserver { _, event ->
            when (event) {
                Lifecycle.Event.ON_START -> mapView.onStart()
                Lifecycle.Event.ON_RESUME -> mapView.onResume()
                Lifecycle.Event.ON_PAUSE -> mapView.onPause()
                Lifecycle.Event.ON_STOP -> mapView.onStop()
                Lifecycle.Event.ON_DESTROY -> if (!mapView.isDestroyed) mapView.onDestroy()
                else -> Unit
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose {
            lifecycleOwner.lifecycle.removeObserver(observer)
            if (!mapView.isDestroyed) mapView.onDestroy()
        }
    }

    Box(modifier = modifier) {
        AndroidView(factory = { mapView }, modifier = Modifier.fillMaxSize())

        // Pin dragging (MapLibre 11 has no marker-drag API): a touch overlay
        // that only consumes events starting on a pin, moves that marker via
        // projection, and commits the new position on release.
        if (draggable) {
            Box(
                modifier = Modifier.fillMaxSize().pointerInput(map, focusMarker, otherMarker) {
                    val readyMap = map ?: return@pointerInput
                    val projection = readyMap.projection
                    val hitRadiusPx = 56.dp.toPx()
                    fun screenOffsetOf(marker: Marker): Offset {
                        val p = projection.toScreenLocation(marker.position)
                        return Offset(p.x, p.y)
                    }
                    awaitPointerEventScope {
                        while (true) {
                            val downEvent = awaitPointerEvent()
                            val down = downEvent.changes.firstOrNull() ?: continue
                            if (down.changedToUp()) continue
                            val focus = focusMarker
                            val other = otherMarker
                            val hitFocus = focus != null &&
                                (down.position - screenOffsetOf(focus)).getDistance() <= hitRadiusPx
                            val hitOther = !hitFocus && other != null &&
                                (down.position - screenOffsetOf(other)).getDistance() <= hitRadiusPx
                            val marker = when {
                                hitFocus -> focus
                                hitOther -> other
                                else -> null
                            } ?: continue
                            val isFocus = hitFocus
                            down.consume()
                            while (true) {
                                val dragEvent = awaitPointerEvent()
                                val dragChange = dragEvent.changes.firstOrNull() ?: break
                                if (dragChange.changedToUp()) {
                                    dragChange.consume()
                                    onDragEndState.value?.invoke(
                                        isFocus,
                                        marker.position.latitude,
                                        marker.position.longitude,
                                    )
                                    break
                                }
                                marker.position = projection.fromScreenLocation(
                                    PointF(dragChange.position.x, dragChange.position.y),
                                )
                                dragChange.consume()
                            }
                        }
                    }
                },
            )
        }

        // Place label chip (bottom-start), like cab apps.
        if (label != null) {
            Surface(
                shape = RoundedCornerShape(50),
                color = cs.surfaceContainer.copy(alpha = 0.92f),
                shadowElevation = 4.dp,
                modifier = Modifier.padding(10.dp).align(Alignment.BottomStart),
            ) {
                Row(
                    modifier = Modifier.padding(horizontal = 12.dp, vertical = 6.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Icon(
                        Icons.Filled.LocationOn, null,
                        tint = cs.primary, modifier = Modifier.size(15.dp),
                    )
                    Spacer(Modifier.width(6.dp))
                    Text(
                        label,
                        style = MaterialTheme.typography.labelMedium,
                        color = cs.onSurface,
                        maxLines = 1, overflow = TextOverflow.Ellipsis,
                    )
                }
            }
        }

        // Zoom +/- (bottom-end) and light/dark switch (top-end).
        if (showZoomControls) Column(modifier = Modifier.padding(10.dp).align(Alignment.BottomEnd)) {
            Surface(
                shape = CircleShape,
                color = cs.surfaceContainer.copy(alpha = 0.95f),
                shadowElevation = 4.dp,
                onClick = { map?.animateCamera(CameraUpdateFactory.zoomIn(), 300) },
                modifier = Modifier.size(38.dp),
            ) {
                Box(contentAlignment = Alignment.Center) {
                    Icon(Icons.Filled.Add, null, tint = cs.onSurface, modifier = Modifier.size(20.dp))
                }
            }
            Spacer(Modifier.size(8.dp))
            Surface(
                shape = CircleShape,
                color = cs.surfaceContainer.copy(alpha = 0.95f),
                shadowElevation = 4.dp,
                onClick = { map?.animateCamera(CameraUpdateFactory.zoomOut(), 300) },
                modifier = Modifier.size(38.dp),
            ) {
                Box(contentAlignment = Alignment.Center) {
                    Icon(Icons.Filled.Remove, null, tint = cs.onSurface, modifier = Modifier.size(20.dp))
                }
            }
        }

        if (onDarkMapChange != null) {
            Surface(
                shape = CircleShape,
                color = cs.surfaceContainer.copy(alpha = 0.95f),
                shadowElevation = 4.dp,
                onClick = { onDarkMapChange(!darkMap) },
                modifier = Modifier.padding(10.dp).align(Alignment.TopEnd).size(42.dp),
            ) {
                Box(contentAlignment = Alignment.Center) {
                    Icon(
                        if (darkMap) Icons.Filled.LightMode else Icons.Filled.DarkMode,
                        contentDescription = if (darkMap) t.themeLight else t.themeDark,
                        tint = cs.onSurface,
                        modifier = Modifier.size(21.dp),
                    )
                }
            }
        }
    }
}

private fun pinIcon(
    context: android.content.Context,
    colorHex: String,
    scale: Float = 1f,
): org.maplibre.android.annotations.Icon =
    IconFactory.getInstance(context).fromBitmap(pinBitmap(colorHex, scale))

private fun pinBitmap(colorHex: String, scale: Float): Bitmap {
    val base = 144f
    val w = (base * scale).toInt().coerceAtLeast(1)
    val h = ((base + 22f) * scale).toInt().coerceAtLeast(1)
    val bitmap = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
    val canvas = Canvas(bitmap)
    val s = scale

    // Soft ground shadow under the pin tip.
    val shadow = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = android.graphics.Color.argb(70, 0, 0, 0)
    }
    canvas.drawOval(
        base * 0.5f * s - 26f * s,
        (base + 8f) * s,
        base * 0.5f * s + 26f * s,
        (base + 20f) * s,
        shadow,
    )

    val fill = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = android.graphics.Color.parseColor(colorHex) }
    val path = Path().apply {
        moveTo(base * 0.25f * s, base * 0.40f * s)
        lineTo(base * 0.75f * s, base * 0.40f * s)
        lineTo(base * 0.50f * s, base * 0.95f * s)
        close()
    }
    canvas.drawPath(path, fill)
    canvas.drawCircle(base * 0.5f * s, base * 0.39f * s, base * 0.25f * s, fill)
    val stroke = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeWidth = base * 0.055f * s
        color = android.graphics.Color.WHITE
    }
    canvas.drawCircle(base * 0.5f * s, base * 0.39f * s, base * 0.25f * s, stroke)
    val inner = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = android.graphics.Color.WHITE }
    canvas.drawCircle(base * 0.5f * s, base * 0.39f * s, base * 0.097f * s, inner)
    return bitmap
}
