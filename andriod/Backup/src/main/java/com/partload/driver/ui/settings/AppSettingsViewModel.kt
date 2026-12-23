package com.partload.driver.ui.settings

import androidx.lifecycle.ViewModel
import com.partload.driver.data.local.TokenStore
import com.partload.driver.data.settings.SettingsRepository
import com.partload.driver.data.transit.PublishedRideRepository
import com.partload.driver.domain.AppLanguage
import com.partload.driver.domain.AppTheme
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.flow.StateFlow

@HiltViewModel
class AppSettingsViewModel @Inject constructor(
    private val settings: SettingsRepository,
    private val tokenStore: TokenStore,
    private val publishedRides: PublishedRideRepository,
) : ViewModel() {

    val language: StateFlow<AppLanguage> = settings.language
    val theme: StateFlow<AppTheme> = settings.theme

    fun setLanguage(language: AppLanguage) = settings.setLanguage(language)
    fun setTheme(theme: AppTheme) = settings.setTheme(theme)

    /** Clears the saved login. The caller then navigates back to the login screen. */
    fun logout() {
        publishedRides.clear()
        tokenStore.clear() // drops the saved access + refresh tokens
        // TODO(backend): also call the logout endpoint to invalidate the refresh token.
    }
}
