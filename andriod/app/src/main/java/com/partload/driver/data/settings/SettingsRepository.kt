package com.partload.driver.data.settings

import android.content.Context
import com.partload.driver.domain.AppLanguage
import com.partload.driver.domain.AppTheme
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import javax.inject.Inject
import javax.inject.Singleton

/** Language + theme, remembered between app launches (not secret, so plain prefs are fine). */
@Singleton
class SettingsRepository @Inject constructor(
    @ApplicationContext context: Context,
) {
    private val prefs = context.getSharedPreferences("app_settings", Context.MODE_PRIVATE)

    private val _language = MutableStateFlow(
        AppLanguage.entries.firstOrNull { it.code == prefs.getString("language", null) } ?: AppLanguage.ENGLISH
    )
    val language: StateFlow<AppLanguage> = _language.asStateFlow()

    private val _theme = MutableStateFlow(
        runCatching { AppTheme.valueOf(prefs.getString("theme", "") ?: "") }.getOrDefault(AppTheme.SYSTEM)
    )
    val theme: StateFlow<AppTheme> = _theme.asStateFlow()

    fun setLanguage(language: AppLanguage) {
        prefs.edit().putString("language", language.code).apply()
        _language.value = language
    }

    fun setTheme(theme: AppTheme) {
        prefs.edit().putString("theme", theme.name).apply()
        _theme.value = theme
    }
}
