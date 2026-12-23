package com.partload.driver.ui.components

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.TextFieldColors
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

@Composable
fun partLoadFieldColors(): TextFieldColors {
    val cs = MaterialTheme.colorScheme
    return OutlinedTextFieldDefaults.colors(
        focusedPlaceholderColor = cs.outline,
        unfocusedPlaceholderColor = cs.outline,
        errorPlaceholderColor = cs.outline,
        disabledPlaceholderColor = cs.outline.copy(alpha = 0.6f),
        unfocusedBorderColor = cs.outlineVariant,
        // Locked fields stay readable but clearly look non-editable
        disabledTextColor = cs.onSurface.copy(alpha = 0.7f),
        disabledBorderColor = cs.outlineVariant.copy(alpha = 0.5f),
        disabledPrefixColor = cs.onSurface.copy(alpha = 0.7f),
        disabledContainerColor = cs.surfaceContainerLow,
    )
}
