package com.partload.driver.ui.navigation

import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.navigation.NavBackStackEntry
import androidx.navigation.NavHostController
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.navigation
import androidx.navigation.compose.rememberNavController
import com.partload.driver.ui.auth.AuthViewModel
import com.partload.driver.ui.auth.OtpScreen
import com.partload.driver.ui.auth.PhoneScreen
import com.partload.driver.ui.auth.RegisterScreen
import com.partload.driver.ui.documents.DocumentsViewModel
import com.partload.driver.ui.documents.DriverDocumentsScreen
import com.partload.driver.ui.documents.VehicleDocumentsScreen
import com.partload.driver.ui.main.MainScreen

object Routes {
    // Auth (nested graph: Phone and OTP share one AuthViewModel)
    const val AUTH_GRAPH = "auth"
    const val PHONE = "phone"
    const val OTP = "otp"
    const val REGISTER = "register"

    // Onboarding documents (nested graph: both steps share one DocumentsViewModel)
    const val DOCUMENTS = "documents"
    const val DRIVER_DOCS = "documents/driver"
    const val VEHICLE_DOCS = "documents/vehicle"

    const val HOME = "home"
}

@Composable
private fun sharedAuthViewModel(navController: NavHostController, entry: NavBackStackEntry): AuthViewModel {
    val parent = remember(entry) { navController.getBackStackEntry(Routes.AUTH_GRAPH) }
    return hiltViewModel(parent)
}

@Composable
fun AppNavGraph(navController: NavHostController = rememberNavController()) {
    // TODO: if a logged-in session exists, start at Routes.HOME (Splash step).
    NavHost(navController = navController, startDestination = Routes.AUTH_GRAPH) {

        navigation(startDestination = Routes.PHONE, route = Routes.AUTH_GRAPH) {
            composable(Routes.PHONE) { entry ->
                val vm = sharedAuthViewModel(navController, entry)
                PhoneScreen(
                    viewModel = vm,
                    onOtpSent = { navController.navigate(Routes.OTP) },
                    onRegisterClick = { navController.navigate(Routes.REGISTER) },
                )
            }
            composable(Routes.OTP) { entry ->
                val vm = sharedAuthViewModel(navController, entry)
                OtpScreen(
                    viewModel = vm,
                    onEditNumber = { navController.popBackStack() },
                    onVerified = { isNewUser ->
                        // New user -> upload documents, existing user -> Home
                        val destination = if (isNewUser) Routes.DOCUMENTS else Routes.HOME
                        navController.navigate(destination) {
                            popUpTo(Routes.AUTH_GRAPH) { inclusive = true }
                        }
                    },
                )
            }
            composable(Routes.REGISTER) {
                RegisterScreen(
                    onRegistered = {
                        navController.navigate(Routes.DOCUMENTS) {
                            popUpTo(Routes.AUTH_GRAPH) { inclusive = true }
                        }
                    },
                    onLoginClick = { navController.popBackStack() },
                )
            }
        }

        navigation(startDestination = Routes.DRIVER_DOCS, route = Routes.DOCUMENTS) {
            composable(Routes.DRIVER_DOCS) { entry ->
                val parent = remember(entry) { navController.getBackStackEntry(Routes.DOCUMENTS) }
                val viewModel: DocumentsViewModel = hiltViewModel(parent)
                DriverDocumentsScreen(
                    viewModel = viewModel,
                    onContinue = { navController.navigate(Routes.VEHICLE_DOCS) },
                )
            }
            composable(Routes.VEHICLE_DOCS) { entry ->
                val parent = remember(entry) { navController.getBackStackEntry(Routes.DOCUMENTS) }
                val viewModel: DocumentsViewModel = hiltViewModel(parent)
                VehicleDocumentsScreen(
                    viewModel = viewModel,
                    onBack = { navController.popBackStack() },
                    onSubmitted = {
                        navController.navigate(Routes.HOME) {
                            popUpTo(Routes.DOCUMENTS) { inclusive = true }
                        }
                    },
                )
            }
        }

        composable(Routes.HOME) {
            MainScreen(
                onUploadDocuments = { navController.navigate(Routes.DOCUMENTS) },
                onLoggedOut = {
                    navController.navigate(Routes.AUTH_GRAPH) {
                        popUpTo(Routes.HOME) { inclusive = true }
                    }
                },
            )
        }
    }
}
