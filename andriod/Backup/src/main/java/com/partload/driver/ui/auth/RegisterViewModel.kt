package com.partload.driver.ui.auth

import androidx.lifecycle.ViewModel
import com.partload.driver.util.isValidUsername
import androidx.lifecycle.viewModelScope
import com.partload.driver.domain.AuthError
import com.partload.driver.domain.AuthIdentity
import com.partload.driver.domain.AuthRepository
import com.partload.driver.domain.RegistrationRequest
import com.partload.driver.domain.toAuthError
import com.partload.driver.util.isValidEmail
import com.partload.driver.util.isValidIndianMobile
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.Job
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.receiveAsFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import javax.inject.Inject

private const val RESEND_SECONDS = 30

data class RegisterUiState(
    val firstName: String = "",
    val lastName: String = "",
    val username: String = "",
    val usernameEdited: Boolean = false, // false = still auto-suggested from the name
    val email: String = "",
    val phone: String = "",
    val photoUri: String? =null,
    val otp: String = "",
    val otpSent: Boolean = false,      // true = form is locked and OTP section is visible
    val isLoading: Boolean = false,
    val resendSeconds: Int = 0,
    val error: AuthError? = null,
) {
    val usernameValid: Boolean get() = isValidUsername(username)
    val emailValid: Boolean get() = email.isBlank() || isValidEmail(email)
    val phoneValid: Boolean get() = isValidIndianMobile(phone)
    val canRequestOtp: Boolean
        get() = firstName.isNotBlank() && lastName.isNotBlank() && usernameValid &&
                emailValid && phoneValid && !isLoading
}


sealed interface RegisterEvent {
    data object Registered : RegisterEvent
}

@HiltViewModel
class RegisterViewModel @Inject constructor(
    private val repo: AuthRepository,
) : ViewModel() {

    private val _state = MutableStateFlow(RegisterUiState())
    val state: StateFlow<RegisterUiState> = _state.asStateFlow()

    private val _events = Channel<RegisterEvent>(Channel.BUFFERED)
    val events = _events.receiveAsFlow()

    private var timerJob: Job? = null

    /** Form edits are ignored once the OTP has been sent (fields are locked). */
    private fun edit(block: RegisterUiState.() -> RegisterUiState) {
        if (_state.value.otpSent) return
        _state.update { it.block().copy(error = null) }
    }

    fun onFirstNameChange(v: String) = edit { copy(firstName = v.take(40)).withSuggestedUsername() }
    fun onLastNameChange(v: String) = edit { copy(lastName = v.take(40)).withSuggestedUsername() }
    fun onUsernameChange(v: String) = edit {
        copy(username = v.filter { it.isLetterOrDigit() || it == '.' || it == '_' }.take(30), usernameEdited = true)
    }
    fun onEmailChange(v: String) = edit { copy(email = v.take(100).trim()) }
    fun onPhoneChange(v: String) = edit { copy(phone = v.filter { it.isDigit() }.take(10)) }
    fun onPhotoChange(uri: String?) = edit { copy(photoUri = uri) }
    /** Until the user types their own username, suggest first initial + last name, e.g. "rsharma". */
    private fun RegisterUiState.withSuggestedUsername(): RegisterUiState {
        if (usernameEdited) return this
        val suggestion = (firstName.trim().take(1) + lastName.trim())
            .lowercase().filter { it.isLetterOrDigit() }.take(30)
        return copy(username = suggestion)
    }

    /** "Verify via OTP" button. */
    fun verifyViaOtp() {
        val s = _state.value
        if (!s.canRequestOtp || s.otpSent) return
        viewModelScope.launch {
            _state.update { it.copy(isLoading = true, error = null) }
            repo.requestRegistrationOtp(AuthIdentity.phone(s.phone))
                .onSuccess {
                    _state.update { it.copy(isLoading = false, otpSent = true, otp = "") }
                    startTimer()
                }
                .onFailure { e ->
                    _state.update { it.copy(isLoading = false, error = e.toAuthError()) }
                }
        }
    }

    fun onOtpChange(value: String) {
        val digits = value.filter { it.isDigit() }.take(OTP_LENGTH)
        _state.update { it.copy(otp = digits, error = null) }
        if (digits.length == OTP_LENGTH) register()
    }

    fun resendOtp() {
        val s = _state.value
        if (!s.otpSent || s.resendSeconds > 0 || s.isLoading) return
        viewModelScope.launch {
            _state.update { it.copy(isLoading = true, error = null) }
            repo.requestRegistrationOtp(AuthIdentity.phone(s.phone))
                .onSuccess {
                    _state.update { it.copy(isLoading = false, otp = "") }
                    startTimer()
                }
                .onFailure { e ->
                    _state.update { it.copy(isLoading = false, error = e.toAuthError()) }
                }
        }
    }

    /** Verifies the OTP and creates the account. */
    fun register() {
        val s = _state.value
        if (!s.otpSent || s.otp.length != OTP_LENGTH || s.isLoading) return
        viewModelScope.launch {
            _state.update { it.copy(isLoading = true, error = null) }
            val request = RegistrationRequest(
                firstName = s.firstName.trim(),
                lastName = s.lastName.trim(),
                username = s.username.trim(),
                email = s.email.trim().ifBlank { null },
                phone = s.phone,
                otp = s.otp,
                photoUri = s.photoUri,
            )
            repo.register(request)
                .onSuccess {
                    _state.update { it.copy(isLoading = false) }
                    _events.send(RegisterEvent.Registered)
                }
                .onFailure { e ->
                    _state.update { it.copy(isLoading = false, otp = "", error = e.toAuthError()) }
                }
        }
    }

    /** "Edit details": unlock the form again and discard the OTP step. */
    fun editDetails() {
        timerJob?.cancel()
        _state.update {
            it.copy(otpSent = false, otp = "", error = null, resendSeconds = 0, isLoading = false)
        }
    }

    private fun startTimer() {
        timerJob?.cancel()
        timerJob = viewModelScope.launch {
            for (s in RESEND_SECONDS downTo 0) {
                _state.update { it.copy(resendSeconds = s) }
                if (s > 0) delay(1000)
            }
        }
    }
}
