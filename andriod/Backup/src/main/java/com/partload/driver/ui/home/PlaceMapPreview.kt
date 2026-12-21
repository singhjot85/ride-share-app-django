@file:Suppress("DEPRECATION")

package com.partload.driver.ui.home

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Path
import android.os.Bundle
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.viewinterop.AndroidView
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.partload.driver.data.transit.PlaceCoordinates
import com.partload.driver.domain.Place
import org.maplibre.android.annotations.Icon
import org.maplibre.android.annotations.IconFactory
import org.maplibre.android.annotations.Marker
import org.maplibre.android.annotations.MarkerOptions
import org.maplibre.android.camera.CameraPosition
import org.maplibre.android.camera.CameraUpdateFactory
import org.maplibre.android.geometry.LatLng
import org.maplibre.android.maps.MapLibreMap
import org.maplibre.android.maps.MapLibreMapOptions
import org.maplibre.android.maps.MapView

private const val MAP_STYLE_URL = "https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json"
private const val COLOR_PREVIEW = "#F97316"
private const val COLOR_OTHER = "#00B07A"

@Composable
fun PlaceMapPreview(
    previewPlace: Place?,
    otherPlace: Place?,
    modifier: Modifier = Modifier,
) {
    val context = LocalContext.current
    var map by remember { mutableStateOf<MapLibreMap?>(null) }
    val markers = remember { mutableListOf<Marker>() }
    val previewIcon = remember(context) { pinIcon(context, COLOR_PREVIEW) }
    val otherIcon = remember(context) { pinIcon(context, COLOR_OTHER) }

    val mapView = remember(context) {
        val initial = previewPlace ?: otherPlace
        val target = initial?.let {
            val geo = PlaceCoordinates.forPlace(it.city, it.state)
            LatLng(geo.latitude, geo.longitude)
        } ?: LatLng(21.0, 78.0)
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
                readyMap.uiSettings.setCompassEnabled(false)
                readyMap.uiSettings.setRotateGesturesEnabled(false)
                readyMap.uiSettings.setTiltGesturesEnabled(false)
                readyMap.setStyle(MAP_STYLE_URL)
                map = readyMap
            }
        }
    }

    LaunchedEffect(map, previewPlace, otherPlace) {
        val readyMap = map ?: return@LaunchedEffect
        markers.forEach { readyMap.removeMarker(it) }
        markers.clear()
        otherPlace?.let { place ->
            val geo = PlaceCoordinates.forPlace(place.city, place.state)
            markers += readyMap.addMarker(
                MarkerOptions()
                    .position(LatLng(geo.latitude, geo.longitude))
                    .title(place.label)
                    .icon(otherIcon)
            )
        }
        previewPlace?.let { place ->
            val geo = PlaceCoordinates.forPlace(place.city, place.state)
            val latLng = LatLng(geo.latitude, geo.longitude)
            markers += readyMap.addMarker(
                MarkerOptions()
                    .position(latLng)
                    .title(place.label)
                    .icon(previewIcon)
            )
            readyMap.animateCamera(
                CameraUpdateFactory.newLatLngZoom(latLng, PlaceCoordinates.mapZoom(place.city, place.state)),
                1200,
            )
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

    AndroidView(factory = { mapView }, modifier = modifier)
}

private fun pinIcon(context: android.content.Context, colorHex: String): Icon {
    val size = 144f
    val bitmap = Bitmap.createBitmap(size.toInt(), size.toInt(), Bitmap.Config.ARGB_8888)
    val canvas = Canvas(bitmap)
    val fill = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = android.graphics.Color.parseColor(colorHex) }
    val path = Path().apply {
        moveTo(size * 0.25f, size * 0.40f)
        lineTo(size * 0.75f, size * 0.40f)
        lineTo(size * 0.50f, size * 0.95f)
        close()
    }
    canvas.drawPath(path, fill)
    canvas.drawCircle(size * 0.5f, size * 0.39f, size * 0.25f, fill)
    val stroke = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeWidth = size * 0.055f
        color = android.graphics.Color.WHITE
    }
    canvas.drawCircle(size * 0.5f, size * 0.39f, size * 0.25f, stroke)
    val inner = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = android.graphics.Color.WHITE }
    canvas.drawCircle(size * 0.5f, size * 0.39f, size * 0.097f, inner)
    return IconFactory.getInstance(context).fromBitmap(bitmap)
}
