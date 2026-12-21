package com.partload.driver.ui.auth

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.produceState
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.partload.driver.ui.components.PartLoadButton
import com.partload.driver.ui.components.partLoadFieldColors
import com.partload.driver.util.loadAvatar

@Composable
fun RegisterScreen(
    onRegistered: () -> Unit,
    onLoginClick: () -> Unit,
    viewModel: RegisterViewModel = hiltViewModel(),
) {
    val state by viewModel.state.collectAsStateWithLifecycle()

    LaunchedEffect(Unit) {
        viewModel.events.collect { event ->
            if (event is RegisterEvent.Registered) onRegistered()
        }
    }

    val formEnabled = !state.otpSent
    val err = state.error

    val emailError =
        if (state.email.isNotBlank() && !state.emailValid) "Enter a valid email address" else null
    val usernameError =
        if (state.username.isNotEmpty() && !state.usernameValid)
            "Use 3-30 letters, digits, dots or underscores" else null
    val phoneError = when {
        !state.otpSent && err != null -> err.message()
        state.phone.isNotEmpty() && !state.phoneValid -> "Enter a valid 10-digit number"
        else -> null
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .systemBarsPadding()
            .imePadding()
            .verticalScroll(rememberScrollState())
            .padding(24.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text("Create your account", style = MaterialTheme.typography.headlineMedium)
        Text(
            "Tell us about yourself. We'll verify your mobile number with an OTP.",
            style = MaterialTheme.typography.bodyMedium,
        )

        ProfilePhotoPicker(
            photoUri = state.photoUri,
            enabled = formEnabled,
            onPhotoChange = viewModel::onPhotoChange,
        )

        FormField(
            label = "First name",
            placeholder = "e.g. Rajesh",
            value = state.firstName,
            onValueChange = viewModel::onFirstNameChange,
            enabled = formEnabled,
            capitalization = KeyboardCapitalization.Words,
        )
        FormField(
            label = "Last name",
            placeholder = "e.g. Sharma",
            value = state.lastName,
            onValueChange = viewModel::onLastNameChange,
            enabled = formEnabled,
            capitalization = KeyboardCapitalization.Words,
        )
        FormField(
            label = "Username",
            placeholder = "e.g. rsharma",
            value = state.username,
            onValueChange = viewModel::onUsernameChange,
            enabled = formEnabled,
            error = usernameError,
        )
        FormField(
            label = "Email (optional)",
            placeholder = "name@example.com",
            value = state.email,
            onValueChange = viewModel::onEmailChange,
            enabled = formEnabled,
            keyboardType = KeyboardType.Email,
            error = emailError,
        )
        FormField(
            label = "Mobile number",
            placeholder = "10-digit mobile number",
            value = state.phone,
            onValueChange = viewModel::onPhoneChange,
            enabled = formEnabled,
            keyboardType = KeyboardType.Phone,
            imeAction = ImeAction.Done,
            prefix = "+91 ",
            error = phoneError,
        )

        if (!state.otpSent) {
            PartLoadButton(
                onClick = viewModel::verifyViaOtp,
                enabled = state.canRequestOtp,
                modifier = Modifier.fillMaxWidth(),
            ) {
                if (state.isLoading) Spinner() else Text("Verify via OTP")
            }
        } else {
            Spacer(Modifier.height(8.dp))
            Text(
                "Enter the 6-digit OTP sent to +91 ${state.phone}",
                style = MaterialTheme.typography.bodyMedium,
            )
            OtpInput(
                value = state.otp,
                onValueChange = viewModel::onOtpChange,
                isError = err != null,
            )
            if (err != null) {
                Text(
                    err.message(),
                    color = MaterialTheme.colorScheme.error,
                    style = MaterialTheme.typography.bodySmall,
                )
            }

            if (state.resendSeconds > 0) {
                Text("Resend OTP in ${state.resendSeconds}s", style = MaterialTheme.typography.bodyMedium)
            } else {
                TextButton(onClick = viewModel::resendOtp, enabled = !state.isLoading) {
                    Text("Resend OTP")
                }
            }
            TextButton(onClick = viewModel::editDetails, enabled = !state.isLoading) {
                Text("Edit details")
            }

            PartLoadButton(
                onClick = viewModel::register,
                enabled = state.otp.length == OTP_LENGTH && !state.isLoading,
                modifier = Modifier.fillMaxWidth(),
            ) {
                if (state.isLoading) Spinner() else Text("Verify & create account")
            }
        }

        TextButton(onClick = onLoginClick, modifier = Modifier.fillMaxWidth()) {
            Text("Already registered? Log in")
        }
    }
}

@Composable
private fun ProfilePhotoPicker(
    photoUri: String?,
    enabled: Boolean,
    onPhotoChange: (String?) -> Unit,
) {
    val context = LocalContext.current
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri ->
        if (uri != null) onPhotoChange(uri.toString())
    }
    val bitmap by produceState<ImageBitmap?>(initialValue = null, photoUri) {
        value = photoUri?.let { loadAvatar(context, it) }
    }
    fun launchPicker() =
        picker.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly))

    Column(
        modifier = Modifier.fillMaxWidth(),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Box(
            modifier = Modifier
                .size(96.dp)
                .alpha(if (enabled) 1f else 0.7f)
                .clip(CircleShape)
                .border(BorderStroke(1.dp, MaterialTheme.colorScheme.outline), CircleShape)
                .clickable(enabled = enabled) { launchPicker() },
            contentAlignment = Alignment.Center,
        ) {
            val img = bitmap
            if (img != null) {
                Image(
                    bitmap = img,
                    contentDescription = "Profile photo",
                    contentScale = ContentScale.Crop,
                    modifier = Modifier.fillMaxSize(),
                )
            } else {
                Text(
                    "Add\nphoto",
                    textAlign = TextAlign.Center,
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.outline,
                )
            }
        }
        if (enabled) {
            Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                TextButton(onClick = ::launchPicker) {
                    Text(if (photoUri == null) "Add profile photo (optional)" else "Change photo")
                }
                if (photoUri != null) {
                    TextButton(onClick = { onPhotoChange(null) }) { Text("Remove") }
                }
            }
        }
    }
}

@Composable
private fun Spinner() {
    CircularProgressIndicator(
        modifier = Modifier.size(20.dp),
        strokeWidth = 2.dp,
        color = MaterialTheme.colorScheme.onPrimaryContainer,
    )
}

/** Label above the field, hint (placeholder) inside it. */
@Composable
private fun FormField(
    label: String,
    placeholder: String,
    value: String,
    onValueChange: (String) -> Unit,
    enabled: Boolean,
    modifier: Modifier = Modifier,
    keyboardType: KeyboardType = KeyboardType.Text,
    capitalization: KeyboardCapitalization = KeyboardCapitalization.None,
    imeAction: ImeAction = ImeAction.Next,
    prefix: String? = null,
    error: String? = null,
) {
    Column(modifier = modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Text(
            label,
            style = MaterialTheme.typography.labelMedium,
            color = MaterialTheme.colorScheme.onSurface,
        )
        OutlinedTextField(
            value = value,
            onValueChange = onValueChange,
            modifier = Modifier.fillMaxWidth(),
            placeholder = { Text(placeholder) },
            enabled = enabled,
            singleLine = true,
            isError = error != null,
            colors = partLoadFieldColors(),
            prefix = if (prefix != null) { { Text(prefix) } } else null,
            supportingText = if (error != null) { { Text(error) } } else null,
            keyboardOptions = KeyboardOptions(
                keyboardType = keyboardType,
                capitalization = capitalization,
                imeAction = imeAction,
            ),
        )
    }
}
