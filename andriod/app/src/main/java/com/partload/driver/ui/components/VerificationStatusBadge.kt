package com.partload.driver.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Error
import androidx.compose.material.icons.filled.Verified
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.partload.driver.ui.i18n.LocalStrings

/** Icon-only badge: green verified tick when verified, red exclamation when not. */
@Composable
fun VerificationStatusBadge(isVerified: Boolean, modifier: Modifier = Modifier) {
    val colors = MaterialTheme.colorScheme
    val t = LocalStrings.current
    val container = if (isVerified) colors.surfaceContainerHigh else colors.errorContainer
    val content = if (isVerified) colors.tertiary else colors.onErrorContainer

    Box(
        modifier = modifier
            .background(container, CircleShape)
            .padding(5.dp),
        contentAlignment = Alignment.Center,
    ) {
        Icon(
            imageVector = if (isVerified) Icons.Filled.Verified else Icons.Filled.Error,
            contentDescription = if (isVerified) t.verified else t.unverified,
            tint = content,
            modifier = Modifier.size(18.dp),
        )
    }
}
