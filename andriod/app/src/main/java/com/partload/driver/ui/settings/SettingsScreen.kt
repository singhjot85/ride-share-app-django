package com.partload.driver.ui.settings

import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.BrightnessAuto
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.DarkMode
import androidx.compose.material.icons.filled.LightMode
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.scale
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.unit.dp
import com.partload.driver.BuildConfig
import com.partload.driver.data.documents.VerificationStatus
import com.partload.driver.domain.AppLanguage
import com.partload.driver.domain.AppTheme
import com.partload.driver.ui.i18n.LocalStrings

@OptIn(ExperimentalMaterial3Api::class, androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
@Composable
fun SettingsScreen(
    language: AppLanguage,
    theme: AppTheme,
    verificationStatus: VerificationStatus?,
    onLanguage: (AppLanguage) -> Unit,
    onTheme: (AppTheme) -> Unit,
    onDebugStatus: (VerificationStatus) -> Unit,
    modifier: Modifier = Modifier,
) {
    val t = LocalStrings.current
    val cs = MaterialTheme.colorScheme

    Column(
        modifier = modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        SectionTitle(t.language, t.languageHint)
        AppLanguage.entries.forEach { lang ->
            ChoiceCard(
                label = lang.nativeName,
                selected = lang == language,
                onClick = { onLanguage(lang) },
            )
        }

        Spacer(Modifier.size(8.dp))
        SectionTitle(t.theme, t.themeHint)
        ChoiceCard(t.themeSystem, theme == AppTheme.SYSTEM, { onTheme(AppTheme.SYSTEM) }, Icons.Filled.BrightnessAuto)
        ChoiceCard(t.themeLight, theme == AppTheme.LIGHT, { onTheme(AppTheme.LIGHT) }, Icons.Filled.LightMode)
        ChoiceCard(t.themeDark, theme == AppTheme.DARK, { onTheme(AppTheme.DARK) }, Icons.Filled.DarkMode)

        // Only in debug builds: stands in for the verification team until the admin panel/backend exists.
        if (BuildConfig.DEBUG) {
            Spacer(Modifier.size(8.dp))
            SectionTitle(t.demoControls, t.demoHint)
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                listOf(
                    VerificationStatus.NOT_SUBMITTED to t.setNotSubmitted,
                    VerificationStatus.PENDING to t.setPending,
                    VerificationStatus.VERIFIED to t.setVerified,
                    VerificationStatus.REJECTED to t.setRejected,
                ).forEach { (status, label) ->
                    FilterChip(
                        selected = verificationStatus == status,
                        onClick = { onDebugStatus(status) },
                        label = { Text(label) },
                    )
                }
            }
        }
        Spacer(Modifier.size(16.dp))
    }
}

@Composable
private fun SectionTitle(title: String, hint: String) {
    Column {
        Text(title, style = MaterialTheme.typography.headlineSmall)
        Text(hint, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.secondary)
    }
}

/** Big tappable row with a tick that pops in when selected. Easy to hit with one thumb. */
@Composable
private fun ChoiceCard(
    label: String,
    selected: Boolean,
    onClick: () -> Unit,
    icon: ImageVector? = null,
) {
    val cs = MaterialTheme.colorScheme
    val border by animateColorAsState(if (selected) cs.primary else cs.outlineVariant, label = "choiceBorder")
    val bg by animateColorAsState(if (selected) cs.primary.copy(alpha = 0.10f) else cs.surfaceContainer, label = "choiceBg")
    val tick by animateFloatAsState(if (selected) 1f else 0f, spring(dampingRatio = 0.5f, stiffness = 400f), label = "tick")

    Surface(
        onClick = onClick,
        shape = MaterialTheme.shapes.large,
        color = bg,
        border = BorderStroke(if (selected) 2.dp else 1.dp, border),
        modifier = Modifier.fillMaxWidth().heightIn(min = 60.dp),
    ) {
        Row(modifier = Modifier.padding(horizontal = 16.dp), verticalAlignment = Alignment.CenterVertically) {
            if (icon != null) {
                Icon(icon, null, tint = if (selected) cs.primary else cs.outline)
                Spacer(Modifier.width(14.dp))
            }
            Text(label, style = MaterialTheme.typography.titleLarge, modifier = Modifier.weight(1f))
            Icon(
                Icons.Filled.CheckCircle, null, tint = cs.primary,
                modifier = Modifier.size(26.dp).scale(tick),
            )
        }
    }
}
