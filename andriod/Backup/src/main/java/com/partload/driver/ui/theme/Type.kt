package com.partload.driver.ui.theme

import androidx.compose.material3.Typography
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontVariation
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.em
import androidx.compose.ui.unit.sp
import com.partload.driver.R
import androidx.compose.ui.text.ExperimentalTextApi



// Variable fonts (minSdk 26 supports variation settings).
@OptIn(ExperimentalTextApi::class)
private fun family(resId: Int) = FontFamily(
    listOf(400, 600, 700).map { w ->
        Font(
            resId = resId,
            weight = FontWeight(w),
            variationSettings = FontVariation.Settings(FontVariation.weight(w)),
        )
    }
)

val SpaceGrotesk = family(R.font.space_grotesk)
val Chivo = family(R.font.chivo)

private fun sg(size: Int, line: Int, weight: Int, spacing: Float = 0f) = TextStyle(
    fontFamily = SpaceGrotesk, fontWeight = FontWeight(weight),
    fontSize = size.sp, lineHeight = line.sp, letterSpacing = spacing.em,
)

private fun body(size: Int, line: Int) = TextStyle(
    fontFamily = Chivo, fontWeight = FontWeight.Normal,
    fontSize = size.sp, lineHeight = line.sp,
)

// Mapping from the design's tailwind scale to Material roles.
val AppTypography = Typography(
    displayLarge = sg(36, 44, 700, -0.02f),      // display-lg
    headlineLarge = sg(28, 36, 700, -0.01f),     // headline-lg
    headlineMedium = sg(22, 28, 600),            // headline-md
    headlineSmall = sg(18, 24, 600),             // headline-sm
    titleLarge = sg(22, 28, 600),                // OTP digits, screen titles
    titleMedium = sg(15, 20, 600, 0.02f),
    labelLarge = sg(15, 20, 600, 0.02f),         // label-lg (buttons)
    labelMedium = sg(13, 18, 600, 0.04f),        // label-md
    labelSmall = sg(11, 14, 700, 0.06f),         // label-sm
    bodyLarge = body(17, 24),
    bodyMedium = body(15, 22),
    bodySmall = body(13, 18),
)
