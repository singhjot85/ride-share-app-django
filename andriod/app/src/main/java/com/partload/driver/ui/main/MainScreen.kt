package com.partload.driver.ui.main

import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Logout
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.LocalShipping
import androidx.compose.material.icons.filled.Mail
import androidx.compose.material.icons.filled.Menu
import androidx.compose.material.icons.outlined.Refresh
import androidx.compose.material.icons.filled.Route
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Badge
import androidx.compose.material3.BadgedBox
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DrawerValue
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalDrawerSheet
import androidx.compose.material3.ModalNavigationDrawer
import androidx.compose.material3.NavigationDrawerItem
import androidx.compose.material3.NavigationDrawerItemDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.material3.rememberDrawerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.partload.driver.ui.components.DriverAvatar
import com.partload.driver.ui.components.VerificationStatusBadge
import com.partload.driver.ui.home.HomeScreen
import com.partload.driver.ui.home.HomeViewModel
import com.partload.driver.ui.home.PublishedRidesScreen
import com.partload.driver.ui.i18n.LocalStrings
import com.partload.driver.ui.info.InfoScreen
import com.partload.driver.ui.orders.OrdersScreen
import com.partload.driver.ui.orders.RequestedOrdersScreen
import com.partload.driver.ui.settings.AppSettingsViewModel
import com.partload.driver.ui.settings.SettingsScreen
import com.partload.driver.data.documents.VerificationStatus
import kotlinx.coroutines.launch

enum class Section { HOME, PUBLISHED, ORDERS, INBOX, INFO, SETTINGS }

/** The app after login: sidebar (HOME / ORDERS / INFO / SETTINGS / LOGOUT) + the selected screen. */
@Composable
fun MainScreen(
    onUploadDocuments: () -> Unit,
    onLoggedOut: () -> Unit,
    viewModel: HomeViewModel = hiltViewModel(),
    settingsViewModel: AppSettingsViewModel = hiltViewModel(),
) {
    val t = LocalStrings.current
    val cs = MaterialTheme.colorScheme
    val state by viewModel.state.collectAsStateWithLifecycle()
    val places by viewModel.allPlaces.collectAsStateWithLifecycle()
    val language by settingsViewModel.language.collectAsStateWithLifecycle()
    val theme by settingsViewModel.theme.collectAsStateWithLifecycle()

    val drawerState = rememberDrawerState(DrawerValue.Closed)
    val scope = rememberCoroutineScope()
    var section by rememberSaveable { mutableStateOf(Section.HOME) }
    var showLogout by rememberSaveable { mutableStateOf(false) }

    // Back: close the sidebar first, then go back to Home, then leave the app.
    BackHandler(enabled = drawerState.isOpen || section != Section.HOME) {
        if (drawerState.isOpen) scope.launch { drawerState.close() } else section = Section.HOME
    }

    fun go(target: Section) {
        section = target
        scope.launch { drawerState.close() }
    }

    val titleFor = { s: Section ->
        when (s) {
            Section.HOME -> t.home
            Section.PUBLISHED -> t.publishedRides
            Section.ORDERS -> t.orders
            Section.INBOX -> t.inbox
            Section.INFO -> t.info
            Section.SETTINGS -> t.settings
        }
    }

    ModalNavigationDrawer(
        drawerState = drawerState,
        drawerContent = {
            ModalDrawerSheet(drawerContainerColor = cs.surfaceContainerLow) {
                // Profile header
                Column(
                    modifier = Modifier.fillMaxWidth().statusBarsPadding().padding(20.dp),
                    verticalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                    DriverAvatar(state.profile.photoPath, state.profile.initials, size = 64.dp)
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(
                            state.profile.fullName,
                            style = MaterialTheme.typography.headlineSmall,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.weight(1f),
                        )
                        state.verificationStatus?.let {
                            Spacer(Modifier.width(6.dp))
                            VerificationStatusBadge(isVerified = it == VerificationStatus.VERIFIED)
                        }
                    }
                }
                HorizontalDivider(color = cs.outlineVariant.copy(alpha = 0.6f))
                Spacer(Modifier.height(8.dp))

                val items = listOf(
                    Triple(Section.HOME, Icons.Filled.Home, t.home),
                    Triple(Section.PUBLISHED, Icons.Filled.Route, t.publishedRides),
                    Triple(Section.ORDERS, Icons.Filled.LocalShipping, t.orders),
                    Triple(Section.INFO, Icons.Filled.Info, t.info),
                    Triple(Section.SETTINGS, Icons.Filled.Settings, t.settings),
                )
                items.forEach { (target, icon, label) ->
                    NavigationDrawerItem(
                        label = { Text(label.uppercase(), style = MaterialTheme.typography.labelLarge) },
                        icon = { Icon(icon, contentDescription = null) },
                        selected = section == target,
                        onClick = { go(target) },
                        modifier = Modifier.padding(NavigationDrawerItemDefaults.ItemPadding),
                        colors = NavigationDrawerItemDefaults.colors(
                            selectedContainerColor = cs.primaryContainer,
                            selectedTextColor = cs.onPrimaryContainer,
                            selectedIconColor = cs.onPrimaryContainer,
                            unselectedContainerColor = androidx.compose.ui.graphics.Color.Transparent,
                        ),
                    )
                }

                Spacer(Modifier.weight(1f))
                HorizontalDivider(color = cs.outlineVariant.copy(alpha = 0.6f))
                NavigationDrawerItem(
                    label = { Text(t.logout.uppercase(), style = MaterialTheme.typography.labelLarge, color = cs.error) },
                    icon = { Icon(Icons.AutoMirrored.Filled.Logout, contentDescription = null, tint = cs.error) },
                    selected = false,
                    onClick = {
                        scope.launch { drawerState.close() }
                        showLogout = true
                    },
                    modifier = Modifier.padding(NavigationDrawerItemDefaults.ItemPadding).navigationBarsPadding(),
                )
            }
        },
    ) {
        Column(modifier = Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding()) {
            // Top bar: menu button, section title, verification badge
            Row(
                modifier = Modifier.fillMaxWidth().padding(horizontal = 8.dp, vertical = 4.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                IconButton(onClick = { scope.launch { drawerState.open() } }) {
                    Icon(Icons.Filled.Menu, contentDescription = t.openMenu)
                }
                Column(modifier = Modifier.weight(1f).padding(start = 4.dp)) {
                    Text("ROUTO", style = MaterialTheme.typography.labelSmall, color = cs.primary)
                    AnimatedContent(
                        targetState = section,
                        transitionSpec = {
                            (fadeIn(tween(250)) + slideInVertically(tween(250)) { it / 2 }) togetherWith fadeOut(tween(120))
                        },
                        label = "title",
                    ) { s -> Text(titleFor(s), style = MaterialTheme.typography.headlineMedium) }
                }
                if (section == Section.PUBLISHED) {
                    if (state.publishedRidesRefreshing) {
                        Box(modifier = Modifier.size(48.dp), contentAlignment = Alignment.Center) {
                            CircularProgressIndicator(modifier = Modifier.size(22.dp), strokeWidth = 2.dp, color = cs.primary)
                        }
                    } else {
                        IconButton(onClick = { viewModel.refreshPublishedRides() }) {
                            Icon(
                                Icons.Outlined.Refresh,
                                contentDescription = t.refresh,
                                tint = cs.primary,
                                modifier = Modifier.size(22.dp),
                            )
                        }
                    }
                }
                val requestedCount = state.orders.count { it.status == "requested" }
                BadgedBox(
                    badge = {
                        if (requestedCount > 0) {
                            Badge { Text(requestedCount.toString()) }
                        }
                    },
                ) {
                    IconButton(onClick = { go(Section.INBOX) }) {
                        Icon(Icons.Filled.Mail, contentDescription = t.inbox)
                    }
                }
            }

            Box(modifier = Modifier.weight(1f).fillMaxWidth()) {
                AnimatedContent(
                    targetState = section,
                    transitionSpec = { fadeIn(tween(300)) togetherWith fadeOut(tween(150)) },
                    label = "section",
                ) { current ->
                    when (current) {
                        Section.HOME -> HomeScreen(
                            state = state,
                            allPlaces = places,
                            onUploadDocuments = onUploadDocuments,
                            onSourcePicked = viewModel::setSource,
                            onDestinationPicked = viewModel::setDestination,
                            onSaveAddress = viewModel::saveAddress,
                            onSwap = viewModel::swapPlaces,
                            onPlaceQueryChange = viewModel::searchPlaces,
                            onVehiclePicked = viewModel::setVehicle,
                            onRemainingLoadChange = viewModel::setRemainingLoadKg,
                            onDepartureChange = viewModel::setDeparture,
                            onEtaChange = viewModel::setEta,
                            onPriceChange = viewModel::setPricePerKg,
                            onDetourChange = viewModel::setMaxDetourKm,
                            onAllowHazardousChange = viewModel::setAllowsHazardous,
                            onPublishRide = viewModel::publishRide,
                            onDismissPublishResult = viewModel::dismissPublishResult,
                            onNextToSummary = viewModel::nextToSummary,
                            onRouteOptionSelected = viewModel::selectRouteOption,
                            onRetryRouteSuggestions = viewModel::retryRouteSuggestions,
                            onHomeScreenEnter = viewModel::ensureRouteSuggestions,
                            onHomeScreenExit = viewModel::onHomeScreenExit,
                            onBackToRoute = viewModel::backToRoute,
                            onNextToDetails = viewModel::nextToDetails,
                            onBackToSummary = viewModel::backToSummary,
                            onCancelEditing = {
                                viewModel.cancelEditing()
                                go(Section.PUBLISHED)
                            },
                            onViewPublishedRides = {
                                viewModel.startNewRide()
                                go(Section.PUBLISHED)
                            },
                        )
                        Section.PUBLISHED -> PublishedRidesScreen(
                            rides = state.publishedRides,
                            deletingTripId = state.deletingTripId,
                            error = state.publishedError,
                            errorMessage = state.publishedErrorMessage,
                            onDelete = viewModel::deletePublishedRide,
                            onPublishNew = {
                                viewModel.startNewRide()
                                go(Section.HOME)
                            },
                            onDismissError = viewModel::dismissPublishedError,
                            refreshFailed = state.publishedRidesRefreshFailed,
                        )
                        Section.INBOX -> RequestedOrdersScreen(
                            orders = state.orders.filter { it.status == "requested" },
                            refreshing = state.ordersRefreshing,
                            actionInProgressId = state.orderActionId,
                            onRefresh = { viewModel.refreshDriverOrders() },
                            onAccept = viewModel::acceptOrder,
                            onReject = viewModel::rejectOrder,
                            onBack = { go(Section.HOME) },
                        )
                        Section.ORDERS -> OrdersScreen(
                            orders = state.orders,
                            onFindLoads = { go(Section.HOME) },
                        )
                        Section.INFO -> InfoScreen(
                            profile = state.profile,
                            isVerified = state.isVerified,
                            details = state.details,
                            vehicle = state.vehicle,
                        )
                        Section.SETTINGS -> SettingsScreen(
                            language = language,
                            theme = theme,
                            onLanguage = settingsViewModel::setLanguage,
                            onTheme = settingsViewModel::setTheme,
                        )
                    }
                }
            }
        }
    }

    if (showLogout) {
        AlertDialog(
            onDismissRequest = { showLogout = false },
            title = { Text(t.logoutTitle) },
            text = { Text(t.logoutMsg) },
            confirmButton = {
                TextButton(onClick = {
                    showLogout = false
                    settingsViewModel.logout()
                    onLoggedOut()
                }) { Text(t.yesLogout, color = cs.error) }
            },
            dismissButton = { TextButton(onClick = { showLogout = false }) { Text(t.cancel) } },
        )
    }
}
