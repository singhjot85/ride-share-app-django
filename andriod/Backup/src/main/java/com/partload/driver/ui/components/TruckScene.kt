package com.partload.driver.ui.components

import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.translate
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.min
import kotlin.math.sin

/** What the truck scene should show. */
sealed interface TruckSceneMode {
    /**
     * Landing-page loop: truck arrives -> boxes are loaded -> drives to the destination ->
     * boxes are unloaded -> tick appears -> truck leaves -> repeat.
     */
    data class DemoLoop(val durationMs: Int = 11_000) : TruckSceneMode

    /**
     * A real trip. [progress] 0..1 is how far the truck is between source and destination.
     * Later you can feed live GPS progress here.
     */
    data class Trip(
        val progress: Float,
        val cargoOnBoard: Boolean,
        val delivered: Boolean,
        val driving: Boolean,
        val pulseSource: Boolean = false,
    ) : TruckSceneMode
}

/**
 * Animated road scene: source pin on the left, destination pin on the right, truck with cargo between.
 * Everything is drawn with Canvas, so it is sharp on every screen and follows the light/dark theme.
 *
 * Pass captions + city names to show labels above the pins (leave blank for a compact scene).
 */
@Composable
fun TruckScene(
    mode: TruckSceneMode,
    modifier: Modifier = Modifier,
    sceneHeight: Dp = 200.dp,
    sourceCaption: String = "",
    sourceCity: String = "",
    destCaption: String = "",
    destCity: String = "",
) {
    val cs = MaterialTheme.colorScheme
    val colors = SceneColors(
        hillFar = cs.surfaceContainerHigh,
        hillNear = cs.surfaceContainerHighest,
        road = cs.onSurface.copy(alpha = 0.10f),
        roadLine = cs.onSurface.copy(alpha = 0.45f),
        cab = cs.primaryContainer,
        cabDark = lerp(cs.primaryContainer, Color.Black, 0.35f),
        glass = Color(0xFFBFE3FF),
        deck = Color(0xFF59647E),
        box = Color(0xFFDDA45E),
        boxDark = Color(0xFFA9743A),
        wheel = Color(0xFF14181F),
        rim = Color(0xFFB8BECB),
        route = cs.outlineVariant,
        routeDone = cs.primary,
        pin = cs.primary,
        pinInner = cs.surface,
        success = cs.tertiary,
        smoke = cs.onSurface.copy(alpha = 0.35f),
    )

    val loopMs = (mode as? TruckSceneMode.DemoLoop)?.durationMs ?: 11_000
    val transition = rememberInfiniteTransition(label = "truckScene")
    // fx: fast 0..1 cycle used for wheels, smoke, road dashes, pulses
    val fx = transition.animateFloat(
        initialValue = 0f,
        targetValue = 1f,
        animationSpec = infiniteRepeatable(tween(650, easing = LinearEasing), RepeatMode.Restart),
        label = "fx",
    )
    // loop: slow 0..1 cycle for the demo story
    val loop = transition.animateFloat(
        initialValue = 0f,
        targetValue = 1f,
        animationSpec = infiniteRepeatable(tween(loopMs, easing = LinearEasing), RepeatMode.Restart),
        label = "loop",
    )

    val trip = mode as? TruckSceneMode.Trip
    val progress = animateFloatAsState(trip?.progress ?: 0f, tween(1400), label = "progress")
    val loadAnim = animateFloatAsState(
        if (trip != null && (trip.cargoOnBoard || trip.delivered)) 1f else 0f, tween(1100), label = "load",
    )
    val unloadAnim = animateFloatAsState(if (trip?.delivered == true) 1f else 0f, tween(1100), label = "unload")
    val checkAnim = animateFloatAsState(if (trip?.delivered == true) 1f else 0f, tween(600), label = "check")

    Box(modifier = modifier.fillMaxWidth().height(sceneHeight)) {
        Canvas(modifier = Modifier.matchParentSize()) {
            val u = min(size.height / 200f, size.width / 330f)
            val truckW = 150f * u
            val startX = size.width * 0.25f - truckW / 2f
            val endX = size.width * 0.75f - truckW / 2f

            val state = if (trip == null) {
                demoState(loop.value, startX, endX, size.width, truckW)
            } else {
                SceneState(
                    x = startX + (endX - startX) * progress.value.coerceIn(0f, 1f),
                    moving = trip.driving,
                    load = loadAnim.value,
                    unload = unloadAnim.value,
                    check = checkAnim.value,
                    pulseSource = trip.pulseSource,
                )
            }
            drawScene(colors, state, fx.value, u, startX, endX, truckW)
        }

        if (sourceCity.isNotBlank() || destCity.isNotBlank()) {
            Row(modifier = Modifier.fillMaxWidth().padding(top = 8.dp)) {
                SceneLabel(sourceCaption, sourceCity, Modifier.weight(1f))
                SceneLabel(destCaption, destCity, Modifier.weight(1f))
            }
        }
    }
}

@Composable
private fun SceneLabel(caption: String, city: String, modifier: Modifier) {
    Column(modifier = modifier.padding(horizontal = 4.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        Text(
            caption.uppercase(),
            style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.outline,
        )
        Text(
            city.ifBlank { "—" },
            style = MaterialTheme.typography.titleMedium,
            color = MaterialTheme.colorScheme.onSurface,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
            textAlign = TextAlign.Center,
        )
    }
}

// ───────────────────────────── state + drawing ─────────────────────────────

private class SceneColors(
    val hillFar: Color, val hillNear: Color, val road: Color, val roadLine: Color,
    val cab: Color, val cabDark: Color, val glass: Color, val deck: Color,
    val box: Color, val boxDark: Color, val wheel: Color, val rim: Color,
    val route: Color, val routeDone: Color, val pin: Color, val pinInner: Color,
    val success: Color, val smoke: Color,
)

private class SceneState(
    val x: Float,          // truck left edge in px
    val moving: Boolean,
    val load: Float,       // 0..1 boxes dropping onto the truck
    val unload: Float,     // 0..1 boxes lifting off
    val check: Float,      // 0..1 "delivered" tick at the destination
    val pulseSource: Boolean,
)

private fun smooth(x: Float): Float {
    val c = x.coerceIn(0f, 1f)
    return c * c * (3f - 2f * c)
}

private fun mix(a: Float, b: Float, t: Float) = a + (b - a) * t

private fun demoState(t: Float, startX: Float, endX: Float, width: Float, truckW: Float): SceneState = when {
    t < 0.08f -> SceneState(mix(-truckW, startX, smooth(t / 0.08f)), true, 0f, 0f, 0f, false)
    t < 0.30f -> SceneState(startX, false, (t - 0.08f) / 0.22f, 0f, 0f, false)
    t < 0.70f -> SceneState(mix(startX, endX, smooth((t - 0.30f) / 0.40f)), true, 1f, 0f, 0f, false)
    t < 0.86f -> SceneState(endX, false, 1f, (t - 0.70f) / 0.16f, smooth((t - 0.74f) / 0.08f), false)
    else -> SceneState(
        x = mix(endX, width + 10f, smooth((t - 0.86f) / 0.14f)),
        moving = true, load = 1f, unload = 1f,
        check = 1f - ((t - 0.86f) / 0.07f).coerceIn(0f, 1f),
        pulseSource = false,
    )
}

/** Each of the 5 boxes gets its own slice of the 0..1 range so they drop one after another. */
private fun boxStep(v: Float, index: Int): Float = ((v - index * 0.15f) / 0.4f).coerceIn(0f, 1f)

private fun DrawScope.drawScene(
    c: SceneColors, s: SceneState, fx: Float, u: Float, startX: Float, endX: Float, truckW: Float,
) {
    val w = size.width
    val h = size.height
    val ground = 168f * u

    drawHills(c, w, ground, u, s.x)

    // Road
    drawRect(c.road, topLeft = Offset(0f, ground), size = Size(w, h - ground))
    val laneY = ground + (h - ground) * 0.55f
    drawLine(
        color = c.roadLine,
        start = Offset(0f, laneY), end = Offset(w, laneY),
        strokeWidth = 3f * u,
        pathEffect = PathEffect.dashPathEffect(floatArrayOf(22f * u, 18f * u), if (s.moving) -fx * 40f * u else 0f),
    )

    // Route line + pins
    val pinY = 62f * u
    val srcX = startX + truckW / 2f
    val dstX = endX + truckW / 2f
    drawLine(
        c.route, Offset(srcX, pinY), Offset(dstX, pinY), strokeWidth = 2.5f * u,
        pathEffect = PathEffect.dashPathEffect(floatArrayOf(7f * u, 7f * u), 0f),
    )
    val truckCenter = (s.x + truckW / 2f).coerceIn(srcX, dstX)
    if (truckCenter > srcX) {
        drawLine(c.routeDone, Offset(srcX, pinY), Offset(truckCenter, pinY), strokeWidth = 3.5f * u, cap = StrokeCap.Round)
    }
    drawPin(c, Offset(srcX, pinY), u)
    if (s.pulseSource) {
        drawCircle(c.pin.copy(alpha = (1f - fx) * 0.5f), radius = (7f + fx * 18f) * u, center = Offset(srcX, pinY))
    }
    drawPin(c, Offset(dstX, pinY), u)
    if (s.check > 0f) {
        val center = Offset(dstX, pinY)
        drawCircle(c.success, radius = (7f + 6f * s.check) * u, center = center)
        val p = Path().apply {
            moveTo(center.x - 5f * u, center.y)
            lineTo(center.x - 1.5f * u, center.y + 4f * u)
            lineTo(center.x + 5.5f * u, center.y - 4f * u)
        }
        drawPath(p, Color.White.copy(alpha = s.check), style = Stroke(width = 2.6f * u, cap = StrokeCap.Round))
    }

    drawTruck(c, s, fx, u, truckW, ground)
}

private fun DrawScope.drawHills(c: SceneColors, w: Float, ground: Float, u: Float, truckX: Float) {
    fun layer(color: Color, base: Float, amp: Float, period: Float, shift: Float) {
        val path = Path()
        path.moveTo(0f, ground)
        var x = 0f
        val step = 12f
        while (x <= w + step) {
            val y = ground - base * u - amp * u * (0.5f + 0.5f * sin((x + shift) / (period * u)))
            path.lineTo(x, y)
            x += step
        }
        path.lineTo(w + step, ground)
        path.close()
        drawPath(path, color)
    }
    // Far hills drift slowly against the truck's direction -> feels like depth.
    layer(c.hillFar, base = 14f, amp = 34f, period = 38f, shift = -truckX * 0.10f)
    layer(c.hillNear, base = 6f, amp = 20f, period = 24f, shift = -truckX * 0.22f + 90f)
}

private fun DrawScope.drawPin(c: SceneColors, center: Offset, u: Float) {
    drawCircle(c.pin, radius = 7f * u, center = center)
    drawCircle(c.pinInner, radius = 3f * u, center = center)
}

private fun DrawScope.drawTruck(c: SceneColors, s: SceneState, fx: Float, u: Float, truckW: Float, ground: Float) {
    val tx = s.x
    val wheelR = 13f * u
    val deckY = ground - 2f * wheelR - 6f * u
    val bob = if (s.moving) sin(fx * 2f * PI.toFloat() * 2f) * 1.1f * u else 0f
    val spin = tx / wheelR + if (s.moving) fx * 2f * PI.toFloat() else 0f

    translate(left = 0f, top = bob) {
        // Flatbed deck + chassis
        drawRoundRect(c.deck, Offset(tx, deckY), Size(106f * u, 8f * u), CornerRadius(2f * u))
        drawRect(c.cabDark, Offset(tx, deckY + 8f * u), Size(truckW, 4f * u))

        // Cargo boxes (3 bottom, 2 top)
        val bs = 26f * u
        for (i in 0 until 5) {
            val inP = boxStep(s.load, i)
            val outP = boxStep(s.unload, i)
            val alpha = (inP * (1f - outP)).coerceIn(0f, 1f)
            if (alpha <= 0.01f) continue
            val eased = 1f - (1f - inP) * (1f - inP) * (1f - inP)
            val yLift = (1f - eased) * 70f * u + outP * 60f * u
            val bx = if (i < 3) tx + 6f * u + i * 31f * u else tx + 21f * u + (i - 3) * 31f * u
            val by = (if (i < 3) deckY - bs else deckY - 2f * bs - 1f * u) - yLift
            drawBox(c, Offset(bx, by), bs, u, alpha)
        }

        // Cab
        val x0 = tx + 110f * u
        val x1 = tx + truckW
        val top = deckY - 52f * u
        val bottom = deckY + 10f * u
        val cab = Path().apply {
            moveTo(x0, bottom); lineTo(x0, top); lineTo(x1 - 16f * u, top)
            lineTo(x1, top + 22f * u); lineTo(x1, bottom); close()
        }
        drawPath(cab, c.cab)
        drawRect(c.cabDark, Offset(x0, top + 38f * u), Size(x1 - x0, 6f * u))
        val glass = Path().apply {
            moveTo(x0 + 8f * u, top + 8f * u); lineTo(x1 - 22f * u, top + 8f * u)
            lineTo(x1 - 8f * u, top + 25f * u); lineTo(x0 + 8f * u, top + 25f * u); close()
        }
        drawPath(glass, c.glass)

        // Headlight + beam
        val lightC = Offset(x1 - 3f * u, bottom - 12f * u)
        if (s.moving) {
            val beam = Path().apply {
                moveTo(lightC.x, lightC.y); lineTo(lightC.x + 46f * u, lightC.y - 14f * u)
                lineTo(lightC.x + 46f * u, lightC.y + 14f * u); close()
            }
            drawPath(beam, Color(0xFFFFE08A).copy(alpha = 0.22f))
        }
        drawCircle(Color(0xFFFFE08A), 4f * u, lightC)

        // Exhaust stack + smoke puffs
        drawRect(c.wheel, Offset(x0 + 3f * u, top - 14f * u), Size(5f * u, 14f * u))
        for (i in 0 until 3) {
            val p = (fx + i / 3f) % 1f
            drawCircle(
                c.smoke.copy(alpha = (1f - p) * c.smoke.alpha),
                radius = (3f + p * 6f) * u,
                center = Offset(x0 + 5.5f * u - p * 30f * u, top - 14f * u - p * 26f * u),
            )
        }
    }

    // Speed lines behind a moving truck
    if (s.moving) {
        for (i in 0 until 3) {
            val p = (fx + i / 3f) % 1f
            val y = deckY + (6f + i * 14f) * u
            val x = tx - (6f + p * 26f) * u
            drawLine(
                c.roadLine.copy(alpha = (1f - p) * 0.6f),
                Offset(x, y), Offset(x - 16f * u, y), strokeWidth = 2.5f * u, cap = StrokeCap.Round,
            )
        }
    }

    // Wheels (drawn last, not affected by body bob)
    for (wx in listOf(20f, 46f, 130f)) {
        drawWheel(c, Offset(tx + wx * u, ground - wheelR), wheelR, spin, u)
    }
}

private fun DrawScope.drawBox(c: SceneColors, topLeft: Offset, size: Float, u: Float, alpha: Float) {
    drawRoundRect(c.box.copy(alpha = alpha), topLeft, Size(size, size), CornerRadius(2f * u))
    drawRect(c.boxDark.copy(alpha = alpha), Offset(topLeft.x + size * 0.42f, topLeft.y), Size(size * 0.16f, size))
    drawRect(c.boxDark.copy(alpha = alpha * 0.5f), Offset(topLeft.x, topLeft.y + size * 0.62f), Size(size, size * 0.1f))
}

private fun DrawScope.drawWheel(c: SceneColors, center: Offset, r: Float, spin: Float, u: Float) {
    drawCircle(c.wheel, r, center)
    drawCircle(c.rim, r * 0.55f, center)
    for (k in 0 until 3) {
        val a = spin + k * (2f * PI.toFloat() / 3f)
        drawLine(
            c.wheel,
            center,
            Offset(center.x + cos(a) * r * 0.55f, center.y + sin(a) * r * 0.55f),
            strokeWidth = 2f * u,
        )
    }
    drawCircle(c.wheel, r * 0.12f, center)
}
