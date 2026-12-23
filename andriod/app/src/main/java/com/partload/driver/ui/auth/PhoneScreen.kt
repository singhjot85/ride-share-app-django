package com.partload.driver.ui.auth

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.material3.TextButton
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.foundation.text.KeyboardOptions
import com.partload.driver.ui.components.PartLoadButton
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import com.partload.driver.domain.AuthChannel
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.partload.driver.ui.components.partLoadFieldColors

@Composable
fun PhoneScreen(
    viewModel: AuthViewModel,
    onOtpSent: () -> Unit,
    onRegisterClick: () -> Unit,
){
    val state by viewModel.state.collectAsStateWithLifecycle()

    LaunchedEffect(Unit) {
        viewModel.events.collect { event ->
            if (event is AuthEvent.OtpSent) onOtpSent()
        }
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .systemBarsPadding()
            .imePadding()
            .padding(24.dp),
        verticalArrangement = Arrangement.Center,
    ) {
        Text("RideShare")
        Text("Welcome, Rider", style = MaterialTheme.typography.headlineMedium)
        Spacer(Modifier.height(8.dp))
        Text(
            if (state.channel == AuthChannel.Phone) "Enter your mobile number. We'll send you an OTP to verify it."
            else "Enter your email address. We'll send you an OTP to verify it.",
            style = MaterialTheme.typography.bodyMedium,
        )
        Spacer(Modifier.height(24.dp))

        if (state.channel == AuthChannel.Phone) {
            OutlinedTextField(
                value = state.phone,
                onValueChange = viewModel::onPhoneChange,
                modifier = Modifier.fillMaxWidth(),
                placeholder = { Text("10-digit mobile number") },
                colors = partLoadFieldColors(),label = { Text("Mobile number") },
                prefix = { Text("+91 ") },
                singleLine = true,
                isError = state.error != null,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Phone),
                supportingText = {
                    val err = state.error
                    if (err != null) Text(err.message())
                    else if (state.phone.isNotEmpty() && !state.phoneValid) Text("Enter a valid 10-digit number")
                },
            )
        } else {
            OutlinedTextField(
                value = state.email,
                onValueChange = viewModel::onEmailChange,
                modifier = Modifier.fillMaxWidth(),
                placeholder = { Text("name@example.com") },
                colors = partLoadFieldColors(), label = { Text("Email address") },
                singleLine = true,
                isError = state.error != null,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email),
                supportingText = {
                    val err = state.error
                    if (err != null) Text(err.message())
                    else if (state.email.isNotEmpty() && !state.emailValid) Text("Enter a valid email address")
                },
            )
        }
        Spacer(Modifier.height(16.dp))

        PartLoadButton(
            onClick = viewModel::sendOtp,
            enabled = state.identifierValid && !state.isLoading,
            modifier = Modifier.fillMaxWidth(),
        ) {
            if (state.isLoading) {
                CircularProgressIndicator(modifier = Modifier.size(20.dp), strokeWidth = 2.dp)
            } else {
                Text("Send OTP")
            }
        }
        TextButton(
            onClick = {
                viewModel.onChannelChange(
                    if (state.channel == AuthChannel.Phone) AuthChannel.Email else AuthChannel.Phone
                )
            },
            modifier = Modifier.fillMaxWidth(),
        ) {
            Text(if (state.channel == AuthChannel.Phone) "Use email instead" else "Use mobile number instead")
        }
        TextButton(onClick = onRegisterClick, modifier = Modifier.fillMaxWidth()) {
            Text("New driver? Register")
        }
    }
}
