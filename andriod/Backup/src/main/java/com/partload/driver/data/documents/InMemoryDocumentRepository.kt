package com.partload.driver.data.documents

import android.net.Uri
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/**
 * Placeholder implementation so the whole flow works end-to-end before the backend exists.
 * Replace the TODOs with real API calls (multipart upload + status endpoint).
 */
@Singleton
class InMemoryDocumentRepository @Inject constructor() : DocumentRepository {

    private val _status = MutableStateFlow<VerificationStatus?>(VerificationStatus.NOT_SUBMITTED)
    override val verificationStatus: StateFlow<VerificationStatus?> = _status.asStateFlow()

    private val _records = MutableStateFlow<Map<DocumentType, DocumentRecord>>(emptyMap())
    override val records: StateFlow<Map<DocumentType, DocumentRecord>> = _records.asStateFlow()

    override suspend fun refreshStatus() {
        // TODO: GET /driver/verification-status and publish the result to _status.
    }

    override suspend fun submitDocuments(documents: Map<DocumentType, Uri>): Result<Unit> {
        // TODO: upload each file (multipart) and POST the verification request.
        delay(1_500)
        _status.value = VerificationStatus.PENDING
        return Result.success(Unit)
    }

    override fun debugSetStatus(status: VerificationStatus) {
        _status.value = status
    }
}
