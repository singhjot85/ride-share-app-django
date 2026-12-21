package com.partload.driver.data.documents

import android.net.Uri
import kotlinx.coroutines.flow.StateFlow

interface DocumentRepository {
    /** Latest known verification status. `null` until it has been loaded. */
    val verificationStatus: StateFlow<VerificationStatus?>

    /** Latest uploaded document per type, with the data OCR extracted from it. */
    val records: StateFlow<Map<DocumentType, DocumentRecord>>

    /** Fetch the current status from the backend (call when Home opens). */
    suspend fun refreshStatus()

    /**
     * Uploads each PDF (the backend then OCR-verifies them asynchronously;
     * watch [verificationStatus] / call [refreshStatus] for the outcome).
     * Fails with a [DocumentException] (network, no customer, invalid file, ...).
     */
    suspend fun submitDocuments(documents: Map<DocumentType, Uri>): Result<Unit>

    /** Demo only (Settings > demo controls): force a status. Remove once the backend decides it. */
    fun debugSetStatus(status: VerificationStatus)
}
