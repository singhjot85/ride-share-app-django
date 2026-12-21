package com.partload.driver.data.documents

import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import android.util.Log
import com.partload.driver.data.local.TokenStore
import com.partload.driver.data.remote.AuthApi
import com.partload.driver.data.remote.CustomerApi
import com.partload.driver.data.remote.DocumentApi
import com.partload.driver.data.remote.IdentificationDto
import com.partload.driver.data.remote.extractCustomerId
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import okhttp3.MediaType.Companion.toMediaTypeOrNull
import okhttp3.MultipartBody
import okhttp3.RequestBody.Companion.toRequestBody
import retrofit2.Response
import java.io.IOException
import javax.inject.Inject
import javax.inject.Singleton

/**
 * Upload flow (after OTP login, which stores the JWT and `user.customer.id`):
 *   1. GET  /customers/{customer_pk}/                   confirms the customer exists for this token
 *   2. POST /customers/{customer_pk}/identifications/   multipart(type, document, customer) -> 201
 *
 * Customer identifications API:
 *   POST /customers/{customer_pk}/identifications/   multipart(type, document, customer) -> 201
 *   GET  /customers/{customer_pk}/identifications/   -> documents uploaded so far
 *
 * An upload is saved immediately with status `pending`. The backend OCR job
 * later flips each record to `verified` (extracted fields in `details`) or
 * `verification-failed` (`details = {"error": "<code>"}`), so Home re-fetches
 * the list while the status is pending.
 */
@Singleton
class RemoteDocumentRepository @Inject constructor(
    @ApplicationContext private val context: Context,
    private val api: DocumentApi,
    private val authApi: AuthApi,
    private val customerApi: CustomerApi,
    private val tokenStore: TokenStore,
    private val json: Json,
) : DocumentRepository {

    private val _status = MutableStateFlow<VerificationStatus?>(VerificationStatus.NOT_SUBMITTED)
    override val verificationStatus: StateFlow<VerificationStatus?> = _status.asStateFlow()

    private val _records = MutableStateFlow<Map<DocumentType, DocumentRecord>>(emptyMap())
    override val records: StateFlow<Map<DocumentType, DocumentRecord>> = _records.asStateFlow()

    /** Files already uploaded, so a retry after another document failed skips them. */
    private val uploadedUris = mutableMapOf<DocumentType, String>()

    // ---- Status ----

    override suspend fun refreshStatus() {
        withContext(Dispatchers.IO) {
            try {
                val customer = customerId() ?: return@withContext
                val response = api.list(customer)
                if (response.isSuccessful) {
                    val text = response.body()?.string().orEmpty()
                    val items = parseList(text)
                    publish(latestPerType(items.mapNotNull { dto ->
                        DocumentType.fromApi(dto.type)?.let { dto.toRecord(it) }
                    }))
                } else {
                    Log.e(TAG, "list identifications failed: HTTP ${response.code()}")
                    if (response.code() == 404) {
                        // Cached id is unknown to the backend; drop it so the next
                        // call re-fetches the customer from the user profile.
                        tokenStore.customerId = null
                    }
                }
                // Any error: keep what we already know instead of flashing a wrong status.
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                // offline: keep the last known status
            }
        }
    }

    /**
     * The CRM customer UUID, from the cache saved at login or — for sessions
     * saved before that id was captured — from `GET /auth/user/`, whose
     * response nests it under `customer.id`. Null when the account has no
     * linked customer or the lookup fails.
     */
    private suspend fun customerId(): String? {
        tokenStore.customerId?.takeIf { it.isNotBlank() }?.let { return it }
        return try {
            val response = authApi.userDetails()
            if (!response.isSuccessful) {
                Log.e(TAG, "user details (customer lookup) failed: HTTP ${response.code()}")
                null
            } else {
                extractCustomerId(json, response.body()?.string().orEmpty())?.also {
                    tokenStore.customerId = it
                }
            }
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            Log.e(TAG, "customer lookup failed", e)
            null
        }
    }

    override fun debugSetStatus(status: VerificationStatus) {
        _status.value = status
    }

    // ---- Upload ----

    /**
     * Step 1 of an upload: GET /customers/{id}/ with the Bearer token. A 404 means the cached
     * id is stale, so it is dropped and re-read once from `GET /auth/user/` before giving up.
     * Other failures (5xx, odd bodies) are not fatal here: the upload itself reports the real error.
     */
    private suspend fun verifiedCustomerId(): String {
        var id = customerId() ?: throw DocumentException(DocumentFailure.NoCustomer)
        var code = customerCode(id)
        if (code == 404) {
            tokenStore.customerId = null
            id = customerId() ?: throw DocumentException(DocumentFailure.NoCustomer)
            code = customerCode(id)
        }
        when (code) {
            404 -> {
                tokenStore.customerId = null
                throw DocumentException(DocumentFailure.NoCustomer)
            }
            401, 403 -> throw DocumentException(DocumentFailure.Unauthorized)
        }
        return id
    }

    private suspend fun customerCode(id: String): Int {
        val response = customerApi.detail(id)
        response.body()?.close()
        response.errorBody()?.close()
        if (!response.isSuccessful) Log.e(TAG, "customer detail failed: HTTP ${response.code()}")
        return response.code()
    }

    override suspend fun submitDocuments(documents: Map<DocumentType, Uri>): Result<Unit> =
        withContext(Dispatchers.IO) {
            try {
                val customer = verifiedCustomerId()

                for ((type, uri) in documents) {
                    if (uploadedUris[type] == uri.toString()) continue
                    val dto = upload(customer, type, uri)
                    mergeRecord(dto.toRecord(type))
                    uploadedUris[type] = uri.toString()
                }
                // Sync with the server list (same source Home reads) before landing there.
                refreshStatus()
                Result.success(Unit)
            } catch (e: CancellationException) {
                throw e
            } catch (e: DocumentException) {
                Result.failure(e)
            } catch (e: IOException) {
                Log.e(TAG, "upload network error", e)
                Result.failure(DocumentException(DocumentFailure.Network))
            } catch (e: Exception) {
                Log.e(TAG, "upload failed", e)
                Result.failure(DocumentException(DocumentFailure.Server))
            }
        }

    private suspend fun upload(customer: String, type: DocumentType, uri: Uri): IdentificationDto {
        val size = fileSize(uri)
        if (size != null && size > MAX_FILE_BYTES) {
            throw DocumentException(DocumentFailure.FileTooLarge, type)
        }
        val bytes = context.contentResolver.openInputStream(uri)?.use { it.readBytes() }
            ?: throw DocumentException(DocumentFailure.InvalidFile, type)
        if (bytes.size > MAX_FILE_BYTES) throw DocumentException(DocumentFailure.FileTooLarge, type)
        // The backend validates the %PDF- magic itself; checking here turns a
        // renamed non-PDF file into a clear "not accepted" instead of a server error.
        if (bytes.size < PDF_MAGIC.size || !bytes.copyOfRange(0, PDF_MAGIC.size).contentEquals(PDF_MAGIC)) {
            throw DocumentException(DocumentFailure.InvalidFile, type)
        }

        val mime = (context.contentResolver.getType(uri) ?: "application/pdf").toMediaTypeOrNull()
        val response = api.upload(
            customerId = customer,
            type = MultipartBody.Part.createFormData("type", type.apiValue),
            document = MultipartBody.Part.createFormData(
                "document", displayName(uri), bytes.toRequestBody(mime),
            ),
            customer = MultipartBody.Part.createFormData("customer", customer),
        )
        val body = response.body()
        if (response.isSuccessful && body != null) return body

        val errorText = response.errorText()
        Log.e(TAG, "upload ${type.apiValue} failed: HTTP ${response.code()} $errorText")
        var failure = when (response.code()) {
            400, 415, 422 -> DocumentFailure.InvalidFile
            413 -> DocumentFailure.FileTooLarge
            401, 403 -> DocumentFailure.Unauthorized
            404 -> DocumentFailure.NoCustomer // customer id unknown to the backend
            else -> DocumentFailure.Server
        }
        val parsedDetail = parseErrorDetail(errorText)
        // Pass the backend's own validation message (e.g. "Document file must
        // not exceed 10 MB.") through errorCode so the UI can show it verbatim.
        var detail = if (failure == DocumentFailure.InvalidFile || failure == DocumentFailure.FileTooLarge) {
            parsedDetail
        } else {
            null
        }
        if (failure == DocumentFailure.Server && parsedDetail == BACKEND_GENERIC_500) {
            // Backend bug workaround (verified live): validate_pdf raises
            // InvalidDocumentError(ValueError), which DRF does not convert to a
            // ValidationError, so corrupt/encrypted/>10-page PDFs come back as a
            // generic 500 instead of a 400. In the upload context that generic
            // 500 means "file not accepted" — say so, until the backend raises
            // serializers.ValidationError there (then the 400 branch above wins).
            failure = DocumentFailure.InvalidFile
            detail = null
        }
        throw DocumentException(failure, type, detail)
    }

    /** Best-effort extraction of a human message from a DRF error body. */
    private fun parseErrorDetail(text: String): String? = try {
        val root = json.parseToJsonElement(text) as? JsonObject ?: return null
        val detail = (root["detail"] as? JsonPrimitive)?.contentOrNull
            ?: root.values.firstNotNullOfOrNull { element ->
                when (element) {
                    is JsonPrimitive -> element.contentOrNull
                    is JsonArray -> (element.firstOrNull() as? JsonPrimitive)?.contentOrNull
                    else -> null
                }
            }
        detail?.takeIf { it.isNotBlank() }?.take(200)
    } catch (e: Exception) {
        null
    }

    // ---- Records / status ----

    private fun mergeRecord(record: DocumentRecord) {
        _records.value = _records.value + (record.type to record)
        forgetFailedUploads(_records.value)
        _status.value = computeStatus(_records.value)
    }

    private fun publish(records: Map<DocumentType, DocumentRecord>) {
        _records.value = records
        forgetFailedUploads(records)
        _status.value = computeStatus(records)
    }

    /**
     * A document the backend OCR rejected must be uploadable again — even when
     * the driver picks the exact same file — so drop its "already uploaded"
     * marker whenever the latest server record for that type is FAILED.
     */
    private fun forgetFailedUploads(records: Map<DocumentType, DocumentRecord>) {
        val iterator = uploadedUris.entries.iterator()
        while (iterator.hasNext()) {
            if (records[iterator.next().key]?.status == UploadStatus.FAILED) iterator.remove()
        }
    }

    /**
     * Any rejected document -> REJECTED; all four required documents verified -> VERIFIED;
     * otherwise uploaded and waiting for the team -> PENDING.
     */
    private fun computeStatus(records: Map<DocumentType, DocumentRecord>): VerificationStatus {
        if (records.isEmpty()) return VerificationStatus.NOT_SUBMITTED
        if (records.values.any { it.status == UploadStatus.FAILED }) return VerificationStatus.REJECTED
        if (DocumentType.all.all { records[it]?.status == UploadStatus.COMPLETED }) {
            return VerificationStatus.VERIFIED
        }
        return if (DocumentType.all.all { it in records }) VerificationStatus.PENDING
        else VerificationStatus.NOT_SUBMITTED
    }

    private fun latestPerType(all: List<DocumentRecord>): Map<DocumentType, DocumentRecord> =
        all.groupBy { it.type }.mapValues { (_, list) -> list.last() } // list order: oldest -> newest

    // ---- Mapping ----

    /** Accepts a plain array or a paginated {"results": [...]} reply. */
    private fun parseList(text: String): List<IdentificationDto> {
        val root = json.parseToJsonElement(text)
        val array = when (root) {
            is JsonArray -> root
            is JsonObject -> root["results"] as? JsonArray ?: JsonArray(emptyList())
            else -> JsonArray(emptyList())
        }
        return array.mapNotNull {
            try { json.decodeFromJsonElement(IdentificationDto.serializer(), it) } catch (e: Exception) { null }
        }
    }

    private fun IdentificationDto.toRecord(type: DocumentType): DocumentRecord {
        // Backend statuses: pending (just uploaded, OCR queued), verified,
        // verification-failed / verification-expired (OCR outcome in `details`).
        val uploadStatus = if (isVerified == true) UploadStatus.COMPLETED else UploadStatus.fromApi(status)
        val fields = detailsToFields(details)
        return DocumentRecord(
            id = id,
            type = type,
            status = uploadStatus,
            fields = fields,
            // OCR failures carry details={"error": "no_text"|...}; surface that code.
            errorCode = if (uploadStatus == UploadStatus.FAILED) {
                fields["error"]?.takeIf { it.isNotBlank() } ?: "verification_failed"
            } else {
                ""
            },
            updatedAt = verifiedOn.orEmpty(),
        )
    }

    /** `details` may be a JSON object (or a string holding one) or plain text. */
    private fun detailsToFields(details: JsonElement?): Map<String, String> {
        if (details == null || details is JsonNull) return emptyMap()
        val obj: JsonObject? = when (details) {
            is JsonObject -> details
            is JsonPrimitive -> try {
                json.parseToJsonElement(details.content) as? JsonObject
            } catch (e: Exception) { null }
            else -> null
        }
        if (obj == null) {
            val text = (details as? JsonPrimitive)?.content
            return if (text.isNullOrBlank()) emptyMap() else mapOf("details" to text)
        }
        val fields = mutableMapOf<String, String>()
        obj.forEach { (key, value) ->
            val text = when (value) {
                is JsonNull -> null
                is JsonPrimitive -> value.content
                is JsonArray -> value.joinToString(", ") { (it as? JsonPrimitive)?.content.orEmpty() }
                else -> null
            }
            if (!text.isNullOrBlank()) fields[key] = text
        }
        return fields
    }

    // ---- File helpers ----

    private fun fileSize(uri: Uri): Long? =
        context.contentResolver.query(uri, arrayOf(OpenableColumns.SIZE), null, null, null)
            ?.use { c -> if (c.moveToFirst() && !c.isNull(0)) c.getLong(0) else null }

    private fun displayName(uri: Uri): String {
        val name = context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)
            ?.use { c -> if (c.moveToFirst()) c.getString(0) else null }
        return (name ?: "document.pdf").let { if (it.endsWith(".pdf", ignoreCase = true)) it else "$it.pdf" }
    }

    private fun Response<*>.errorText(): String =
        try { errorBody()?.string().orEmpty().take(300) } catch (e: Exception) { "" }

    private companion object {
        const val TAG = "RemoteDocuments"
        const val MAX_FILE_BYTES = 10L * 1024 * 1024

        /** Every PDF starts with this header; the backend checks it too. */
        val PDF_MAGIC = "%PDF-".toByteArray(Charsets.US_ASCII)

        /** Exact `detail` of the backend's generic 500 handler response. */
        const val BACKEND_GENERIC_500 = "An unexpected error occurred. Please try again later."
    }
}
