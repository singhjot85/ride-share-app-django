package com.partload.driver.data.documents

/**
 * Processing state of one uploaded PDF.
 * Backend `IdentityStatusChoices` values: `un-verified`, `pending`, `verified`,
 * `verification-failed`, `verification-expired`. The old `failed`/`rejected`/
 * `completed` spellings are kept as fallbacks so a renamed status never silently
 * reads as still-pending.
 */
enum class UploadStatus {
    PENDING, PROCESSING, COMPLETED, FAILED;

    val isTerminal: Boolean get() = this == COMPLETED || this == FAILED

    companion object {
        fun fromApi(value: String?): UploadStatus = when (value?.lowercase()) {
            "verified", "completed" -> COMPLETED
            "verification-failed", "verification-expired", "failed", "rejected" -> FAILED
            "processing" -> PROCESSING
            else -> PENDING // "pending", "un-verified", anything unknown
        }
    }
}

/**
 * One uploaded document as the backend knows it.
 * [fields] holds the sanitized OCR values by their API names (license_number, valid_upto, ...);
 * missing / null values are left out.
 */
data class DocumentRecord(
    val id: String,
    val type: DocumentType,
    val status: UploadStatus,
    val fields: Map<String, String> = emptyMap(),
    val errorCode: String = "",
    val confidence: Double? = null,
    val updatedAt: String = "",
)

enum class DocumentFailure {
    Network,        // no connection / timeout
    NoCustomer,     // account is not linked to a CRM customer
    Unauthorized,   // 401: login expired
    FileTooLarge,   // > 10 MB (checked before uploading)
    InvalidFile,    // 400: not a PDF, encrypted, > 10 pages, ...
    OcrFailed,      // upload accepted but OCR ended in `verification-failed` (see errorCode)
    Server,         // 5xx / 503 queue failure / unexpected reply
}

class DocumentException(
    val failure: DocumentFailure,
    val type: DocumentType? = null,
    val errorCode: String? = null,
) : Exception("${failure.name}${type?.let { " ($it)" } ?: ""}${errorCode?.let { ": $it" } ?: ""}")
