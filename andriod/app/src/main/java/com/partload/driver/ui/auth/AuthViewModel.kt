package com.partload.driver.ui.auth

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.partload.driver.domain.AuthChannel
import com.partload.driver.domain.AuthError
import com.partload.driver.domain.AuthIdentity
import com.partload.driver.domain.AuthRepository
import com.partload.driver.domain.toAuthError
import com.partload.driver.util.isValidEmail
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

const val OTP_LENGTH = 6
private const val RESEND_SECONDS = 30

data class AuthUiState(
    val channel: AuthChannel = AuthChannel.Phone,
    val phone: String = "",
    val email: String = "",
    val otp: String = "",
    val isLoading: Boolean = false,
    val resendSeconds: Int = 0,
    val error: AuthError? = null,
) {
    // Indian mobile numbers: 10 digits starting with 6-9
    val phoneValid: Boolean get() = phone.length == 10 && phone[0] in '6'..'9'
    val emailValid: Boolean get() = isValidEmail(email)

    val identifierValid: Boolean
        get() = if (channel == AuthChannel.Phone) phoneValid else emailValid
    val identity: AuthIdentity
        get() = if (channel == AuthChannel.Phone) AuthIdentity.phone(phone) else AuthIdentity.email(email)
    /** What the OTP screen shows as "sent to ...". */
    val displayIdentifier: String
        get() = if (channel == AuthChannel.Phone) "+91 $phone" else email.trim()
}

sealed interface AuthEvent {
    data object OtpSent : AuthEvent
    data class Verified(val isNewUser: Boolean) : AuthEvent
}

@HiltViewModel
class AuthViewModel @Inject constructor(
    private val repo: AuthRepository,
) : ViewModel() {

    private val _state = MutableStateFlow(AuthUiState())
    val state: StateFlow<AuthUiState> = _state.asStateFlow()

    private val _events = Channel<AuthEvent>(Channel.BUFFERED)
    val events = _events.receiveAsFlow()

    private var timerJob: Job? = null

    fun onPhoneChange(value: String) {
        val digits = value.filter { it.isDigit() }.take(10)
        _state.update { it.copy(phone = digits, error = null) }
    }

    fun onEmailChange(value: String) {
        _state.update { it.copy(email = value.take(100).trim(), error = null) }
    }

    /** Switches the login between mobile-number OTP and email OTP. */
    fun onChannelChange(channel: AuthChannel) {
        _state.update { it.copy(channel = channel, error = null) }
    }

    fun onOtpChange(value: String) {
        val digits = value.filter { it.isDigit() }.take(OTP_LENGTH)
        _state.update { it.copy(otp = digits, error = null) }
        if (digits.length == OTP_LENGTH) verifyOtp()
    }

    fun sendOtp() {
        val s = _state.value
        if (!s.identifierValid || s.isLoading) return
        viewModelScope.launch {
            _state.update { it.copy(isLoading = true, error = null) }
            repo.requestOtp(s.identity)
                .onSuccess {
                    _state.update { it.copy(isLoading = false, otp = "") }
                    startTimer()
                    _events.send(AuthEvent.OtpSent)
                }
                .onFailure { e ->
                    _state.update { it.copy(isLoading = false, error = e.toAuthError()) }
                }
        }
    }

    fun verifyOtp() {
        val s = _state.value
        if (s.otp.length != OTP_LENGTH || s.isLoading) return
        viewModelScope.launch {
            _state.update { it.copy(isLoading = true, error = null) }
            repo.verifyOtp(s.identity, s.otp)
                .onSuccess { result ->
                    _state.update { it.copy(isLoading = false) }
                    _events.send(AuthEvent.Verified(result.isNewUser))
                }
                .onFailure { e ->
                    _state.update { it.copy(isLoading = false, otp = "", error = e.toAuthError()) }
                }
        }
    }

    /** User tapped "Change number" or pressed back on the OTP screen. */
    fun editNumber() {
        timerJob?.cancel()
        _state.update { it.copy(otp = "", error = null, resendSeconds = 0, isLoading = false) }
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
