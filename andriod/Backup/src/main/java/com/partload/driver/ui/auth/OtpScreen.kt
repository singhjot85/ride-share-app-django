package com.partload.driver.ui.auth

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.systemBarsPadding
import com.partload.driver.ui.components.PartLoadButton
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle

@Composable
fun OtpScreen(
    viewModel: AuthViewModel,
    onEditNumber: () -> Unit,
    onVerified: (isNewUser: Boolean) -> Unit,
) {
    val state by viewModel.state.collectAsStateWithLifecycle()

    LaunchedEffect(Unit) {
        viewModel.events.collect { event ->
            if (event is AuthEvent.Verified) onVerified(event.isNewUser)
        }
    }

    fun editNumber() {
        viewModel.editNumber()
        onEditNumber()
    }
    BackHandler { editNumber() }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .systemBarsPadding()
            .imePadding()
            .padding(24.dp),
        verticalArrangement = Arrangement.Center,
    ) {
        Text("Enter the code", style = MaterialTheme.typography.headlineMedium)
        Spacer(Modifier.height(8.dp))
        Text(
            "We sent a 6-digit OTP to ${state.displayIdentifier}",
            style = MaterialTheme.typography.bodyMedium,
        )
        TextButton(onClick = ::editNumber) { Text(if (state.channel == com.partload.driver.domain.AuthChannel.Phone) "Change number" else "Change email") }
        Spacer(Modifier.height(16.dp))

        OtpInput(
            value = state.otp,
            onValueChange = viewModel::onOtpChange,
            isError = state.error != null,
        )

        state.error?.let {
            Spacer(Modifier.height(8.dp))
            Text(it.message(), color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall)
        }

        Spacer(Modifier.height(16.dp))
        if (state.resendSeconds > 0) {
            Text("Resend OTP in ${state.resendSeconds}s", style = MaterialTheme.typography.bodyMedium)
        } else {
            TextButton(onClick = viewModel::sendOtp, enabled = !state.isLoading) { Text("Resend OTP") }
        }

        Spacer(Modifier.height(16.dp))
        PartLoadButton(
            onClick = viewModel::verifyOtp,
            enabled = state.otp.length == OTP_LENGTH && !state.isLoading,
            modifier = Modifier.fillMaxWidth(),
        ) {
            if (state.isLoading) {
                CircularProgressIndicator(modifier = Modifier.size(20.dp), strokeWidth = 2.dp)
            } else {
                Text("Verify")
            }
        }
    }
}
