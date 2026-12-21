package com.partload.driver.ui.home

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.scale
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.withTransform
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import com.partload.driver.ui.components.PartLoadButton
import com.partload.driver.ui.i18n.LocalStrings
import kotlin.math.sin
import kotlin.random.Random

private data class ConfettiPiece(
    val xFraction: Float,
    val delayFraction: Float,
    val size: Float,
    val colorIndex: Int,
    val drift: Float,
    val spin: Float,
    val circle: Boolean,
)

@Composable
fun PublishSuccessDialog(
    tripId: String,
    routeLabel: String?,
    onViewRides: () -> Unit,
    onDismiss: () -> Unit,
) {
    val t = LocalStrings.current
    val cs = MaterialTheme.colorScheme
    Dialog(onDismissRequest = onDismiss) {
        Surface(shape = MaterialTheme.shapes.extraLarge, color = cs.surfaceContainer) {
            Box {
                ConfettiCanvas(
                    colors = listOf(cs.primary, cs.tertiary, Color(0xFFFFD93B), cs.secondary, Color(0xFFFF8A80)),
                    modifier = Modifier.matchParentSize(),
                )
                Column(
                    modifier = Modifier.padding(horizontal = 24.dp, vertical = 28.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                    val scale = remember { Animatable(0.4f) }
                    LaunchedEffect(Unit) {
                        scale.animateTo(1f, spring(dampingRatio = Spring.DampingRatioMediumBouncy))
                    }
                    Box(
                        modifier = Modifier
                            .size(78.dp)
                            .scale(scale.value)
                            .background(cs.tertiaryContainer.copy(alpha = 0.25f), CircleShape),
                        contentAlignment = Alignment.Center,
                    ) {
                        Icon(Icons.Filled.CheckCircle, null, tint = cs.tertiary, modifier = Modifier.size(44.dp))
                    }
                    Text(
                        t.ridePublished,
                        style = MaterialTheme.typography.headlineSmall,
                        textAlign = TextAlign.Center,
                    )
                    if (routeLabel != null) {
                        Text(routeLabel, style = MaterialTheme.typography.bodyMedium, color = cs.secondary, textAlign = TextAlign.Center)
                    }
                    Text("${t.tripId}: ${tripId.take(8)}…", style = MaterialTheme.typography.bodySmall, color = cs.outline)
                    Spacer(Modifier.height(6.dp))
                    PartLoadButton(onClick = onViewRides, modifier = Modifier.fillMaxWidth()) {
                        Text(t.viewPublishedRides)
                    }
                    TextButton(onClick = onDismiss) { Text(t.closeResults) }
                }
            }
        }
    }
}

@Composable
private fun ConfettiCanvas(colors: List<Color>, modifier: Modifier = Modifier) {
    val progress = remember { Animatable(0f) }
    val pieces = remember {
        val random = Random(42)
        List(70) { index ->
            ConfettiPiece(
                xFraction = random.nextFloat(),
                delayFraction = (index % 10) * 0.04f,
                size = random.nextFloat() * 8f + 6f,
                colorIndex = random.nextInt(colors.size),
                drift = random.nextFloat() * 36f - 18f,
                spin = random.nextFloat() * 540f,
                circle = random.nextBoolean(),
            )
        }
    }
    LaunchedEffect(Unit) {
        progress.animateTo(1f, tween(durationMillis = 1800))
    }
    Canvas(modifier = modifier.fillMaxSize()) {
        val width = size.width
        val height = size.height
        pieces.forEach { piece ->
            val local = ((progress.value - piece.delayFraction) / (1f - piece.delayFraction))
                .coerceIn(0f, 1f)
            if (local <= 0f || local >= 1f) return@forEach
            val x = piece.xFraction * width + sin(local * 9.0).toFloat() * piece.drift * local
            val y = -24f + local * (height + 48f)
            val alpha = (1f - local * local).coerceIn(0f, 1f)
            val color = colors[piece.colorIndex].copy(alpha = alpha)
            withTransform({
                rotate(piece.spin * local, Offset(x, y))
            }) {
                if (piece.circle) {
                    drawCircle(color = color, radius = piece.size / 2f, center = Offset(x, y))
                } else {
                    drawRoundRect(
                        color = color,
                        topLeft = Offset(x - piece.size / 2f, y - piece.size * 0.3f),
                        size = Size(piece.size, piece.size * 0.6f),
                        cornerRadius = CornerRadius(2f, 2f),
                    )
                }
            }
        }
    }
}
