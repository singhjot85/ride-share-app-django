package com.partload.driver.ui.documents

import android.net.Uri
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.partload.driver.data.documents.DocumentException
import com.partload.driver.data.documents.DocumentFailure
import com.partload.driver.data.documents.DocumentRepository
import com.partload.driver.data.documents.DocumentType
import com.partload.driver.data.documents.UploadedDocument
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asSharedFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

sealed class DocumentsError {
    abstract fun message(): String

    object Network : DocumentsError() {
        override fun message() = "Couldn't submit your documents. Check your connection and try again."
    }

    object NoCustomer : DocumentsError() {
        override fun message() =
            "Your account isn't linked to a customer profile yet. Please contact support."
    }

    object SessionExpired : DocumentsError() {
        override fun message() = "Your session has expired. Please log in again."
    }

    object Server : DocumentsError() {
        override fun message() = "Something went wrong on our side. Please try again in a moment."
    }

    /** A specific document was refused (wrong file, too large, unreadable, ...). */
    data class Document(val text: String) : DocumentsError() {
        override fun message() = text
    }
}

private fun DocumentException.toUiError(): DocumentsError {
    val name = type?.title ?: "Document"
    return when (failure) {
        DocumentFailure.Network -> DocumentsError.Network
        DocumentFailure.NoCustomer -> DocumentsError.NoCustomer
        DocumentFailure.Unauthorized -> DocumentsError.SessionExpired
        DocumentFailure.Server -> DocumentsError.Server
        DocumentFailure.FileTooLarge -> DocumentsError.Document(
            errorCode?.takeIf { it.isNotBlank() }
                ?: "$name is larger than 10 MB. Please upload a smaller PDF."
        )
        DocumentFailure.InvalidFile -> DocumentsError.Document(
            // errorCode carries the backend's validation message when it sent one.
            errorCode?.takeIf { it.isNotBlank() }
                ?: "$name was not accepted. Use a PDF up to 10 MB and 10 pages, without a password."
        )
        DocumentFailure.OcrFailed -> DocumentsError.Document(
            when (errorCode) {
                // Backend OCR error codes (details={"error": ...} after verification-failed).
                "no_text", "no_data_extracted" ->
                    "We couldn't read any text in $name. Please upload a clearer PDF."
                "unknown_document_type" -> "This doesn't look like a valid $name. Please upload the right document."
                "invalid_pdf", "document_error" -> "$name is not a valid PDF. Please upload it again."
                else -> "We couldn't process $name. Please upload it again."
            }
        )
    }
}

data class DocumentsUiState(
    val documents: Map<DocumentType, UploadedDocument> = emptyMap(),
    val isSubmitting: Boolean = false,
    val error: DocumentsError? = null,
) {
    val driverDocsComplete: Boolean
        get() = DocumentType.driverDocuments.all { it in documents }

    val vehicleDocsComplete: Boolean
        get() = DocumentType.vehicleDocuments.all { it in documents }

    val allComplete: Boolean
        get() = driverDocsComplete && vehicleDocsComplete
}

sealed interface DocumentsEvent {
    /** Documents were sent for verification; go to Home. */
    object Submitted : DocumentsEvent
}

/** Shared by both onboarding steps (scoped to the "documents" nav graph). */
@HiltViewModel
class DocumentsViewModel @Inject constructor(
    private val repository: DocumentRepository,
) : ViewModel() {

    private val _state = MutableStateFlow(DocumentsUiState())
    val state: StateFlow<DocumentsUiState> = _state.asStateFlow()

    private val _events = MutableSharedFlow<DocumentsEvent>()
    val events: SharedFlow<DocumentsEvent> = _events.asSharedFlow()

    fun onDocumentPicked(type: DocumentType, uri: Uri, fileName: String) {
        _state.update {
            it.copy(documents = it.documents + (type to UploadedDocument(uri, fileName)), error = null)
        }
    }

    fun onDocumentRemoved(type: DocumentType) {
        _state.update { it.copy(documents = it.documents - type) }
    }

    fun submit() {
        val current = _state.value
        if (!current.allComplete || current.isSubmitting) return

        viewModelScope.launch {
            _state.update { it.copy(isSubmitting = true, error = null) }
            repository
                .submitDocuments(current.documents.mapValues { it.value.uri })
                .onSuccess {
                    _state.update { it.copy(isSubmitting = false) }
                    _events.emit(DocumentsEvent.Submitted)
                }
                .onFailure { e ->
                    val error = (e as? DocumentException)?.toUiError() ?: DocumentsError.Network
                    _state.update { it.copy(isSubmitting = false, error = error) }
                }
        }
    }
}
