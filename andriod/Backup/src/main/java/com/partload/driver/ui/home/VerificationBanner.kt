package com.partload.driver.ui.home

import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Error
import androidx.compose.material.icons.filled.Schedule
import androidx.compose.material.icons.filled.UploadFile
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.draw.scale
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.partload.driver.data.documents.VerificationStatus
import com.partload.driver.ui.components.AppCard
import com.partload.driver.ui.components.PartLoadButton
import com.partload.driver.ui.i18n.LocalStrings

/**
 * Status card + 3-step tracker (Documents -> Checking -> Verified).
 * When the status changes the card slides/fades to the new message, and the tracker line animates forward.
 */
@Composable
fun VerificationBanner(
    status: VerificationStatus,
    onUploadDocuments: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val t = LocalStrings.current
    AppCard(modifier) {
        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
            AnimatedContent(
                targetState = status,
                transitionSpec = {
                    (fadeIn(tween(350)) + slideInVertically(tween(350)) { it / 4 }) togetherWith
                        (fadeOut(tween(200)) + slideOutVertically(tween(200)) { -it / 4 })
                },
                label = "bannerContent",
            ) { s ->
                when (s) {
                    VerificationStatus.NOT_SUBMITTED -> BannerBody(
                        Icons.Filled.UploadFile, t.uploadDocsTitle, t.uploadDocsMsg,
                        actionLabel = t.uploadDocsBtn, onAction = onUploadDocuments, pulse = true,
                    )
                    VerificationStatus.PENDING -> BannerBody(
                        Icons.Filled.Schedule, t.pendingTitle, t.pendingMsg, spinIcon = true,
                    )
                    VerificationStatus.REJECTED -> BannerBody(
                        Icons.Filled.Error, t.rejectedTitle, t.rejectedMsg,
                        actionLabel = t.reuploadBtn, onAction = onUploadDocuments, isError = true,
                    )
                    VerificationStatus.VERIFIED -> Unit
                }
            }
            VerificationTracker(status)
        }
    }
}

@Composable
private fun BannerBody(
    icon: ImageVector,
    title: String,
    message: String,
    actionLabel: String? = null,
    onAction: () -> Unit = {},
    isError: Boolean = false,
    pulse: Boolean = false,
    spinIcon: Boolean = false,
) {
    val cs = MaterialTheme.colorScheme
    val accent = if (isError) cs.error else cs.primary
    val infinite = rememberInfiniteTransition(label = "bannerIcon")
    val pulseScale by infinite.animateFloat(
        1f, if (pulse) 1.12f else 1f, infiniteRepeatable(tween(900), RepeatMode.Reverse), label = "pulse",
    )
    val spin by infinite.animateFloat(
        0f, if (spinIcon) 360f else 0f, infiniteRepeatable(tween(2400, easing = androidx.compose.animation.core.LinearEasing)), label = "spin",
    )
    Column {
        Row(verticalAlignment = Alignment.Top) {
            Box(
                modifier = Modifier
                    .size(44.dp)
                    .scale(pulseScale)
                    .background(cs.surfaceContainerLowest, CircleShape),
                contentAlignment = Alignment.Center,
            ) {
                Icon(icon, contentDescription = null, tint = accent, modifier = Modifier.rotate(spin))
            }
            Spacer(Modifier.width(12.dp))
            Column(modifier = Modifier.weight(1f)) {
                Text(title, style = MaterialTheme.typography.headlineSmall)
                Spacer(Modifier.height(4.dp))
                Text(message, style = MaterialTheme.typography.bodyMedium, color = cs.secondary)
            }
        }
        if (actionLabel != null) {
            Spacer(Modifier.height(16.dp))
            PartLoadButton(onClick = onAction, modifier = Modifier.fillMaxWidth()) { Text(actionLabel) }
        }
    }
}

/** ●───●───○  Documents → Checking → Verified. The filled line animates to the current step. */
@Composable
private fun VerificationTracker(status: VerificationStatus) {
    val t = LocalStrings.current
    val cs = MaterialTheme.colorScheme
    // 0 = docs not sent, 1 = docs sent (checking), 2 = verified
    val step = when (status) {
        VerificationStatus.NOT_SUBMITTED, VerificationStatus.REJECTED -> 0
        VerificationStatus.PENDING -> 1
        VerificationStatus.VERIFIED -> 2
    }
    val lineProgress by animateFloatAsState(step / 2f, tween(900, easing = FastOutSlowInEasing), label = "trackerLine")
    val labels = listOf(t.stepDocs, t.stepReview, t.stepVerified)

    Column {
        Box(modifier = Modifier.fillMaxWidth().height(28.dp), contentAlignment = Alignment.CenterStart) {
            // grey base line + coloured progress line, spanning dot centres
            Box(modifier = Modifier.fillMaxWidth().padding(horizontal = 14.dp)) {
                Box(Modifier.fillMaxWidth().height(4.dp).background(cs.outlineVariant, CircleShape))
                Box(Modifier.fillMaxWidth(lineProgress).height(4.dp).background(cs.tertiary, CircleShape))
            }
            Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                labels.indices.forEach { i -> TrackerDot(done = i < step, current = i == step) }
            }
        }
        Spacer(Modifier.height(6.dp))
        Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            labels.forEachIndexed { i, label ->
                Text(
                    label,
                    style = MaterialTheme.typography.labelSmall,
                    color = if (i <= step) cs.onSurface else cs.outline,
                    textAlign = when (i) { 0 -> TextAlign.Start; 1 -> TextAlign.Center; else -> TextAlign.End },
                    modifier = Modifier.weight(1f),
                )
            }
        }
    }
}

@Composable
private fun TrackerDot(done: Boolean, current: Boolean) {
    val cs = MaterialTheme.colorScheme
    val fill by animateColorAsState(
        when {
            done -> cs.tertiary
            current -> cs.primary
            else -> cs.surfaceContainerHighest
        },
        tween(500), label = "dot",
    )
    val infinite = rememberInfiniteTransition(label = "dotPulse")
    val ring by infinite.animateFloat(
        0f, 1f, infiniteRepeatable(tween(1200), RepeatMode.Restart), label = "ring",
    )
    Box(modifier = Modifier.size(28.dp), contentAlignment = Alignment.Center) {
        if (current) {
            Box(
                Modifier
                    .size(28.dp)
                    .scale(0.6f + ring * 0.4f)
                    .alpha(1f - ring)
                    .background(cs.primary.copy(alpha = 0.5f), CircleShape),
            )
        }
        Box(
            modifier = Modifier.size(22.dp).background(fill, CircleShape),
            contentAlignment = Alignment.Center,
        ) {
            if (done) Icon(Icons.Filled.Check, null, tint = cs.onTertiary, modifier = Modifier.size(14.dp))
        }
    }
}
