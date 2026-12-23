package com.partload.driver.data.remote

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonElement
import okhttp3.MultipartBody
import okhttp3.ResponseBody
import retrofit2.Response
import retrofit2.http.GET
import retrofit2.http.Multipart
import retrofit2.http.POST
import retrofit2.http.Part
import retrofit2.http.Path

/**
 * Customer identification (KYC) documents, scoped under the customer:
 *   /customers/{customer_pk}/identifications/
 * The customers service lives under /api/customers/v1/ (same style as /api/users/v1/).
 * Paths keep the trailing slash: multipart requests are not replayed after a redirect.
 */
object DocumentPaths {
    const val IDENTIFICATIONS = "/api/customers/v1/customers/{customer_pk}/identifications/"
    const val IDENTIFICATION_DETAIL = "/api/customers/v1/customers/{customer_pk}/identifications/{id}/"
}

@Serializable
data class IdentificationDto(
    val id: String,
    val customer: String? = null,
    /** aadhaar, pan, driving_license, registration_certificate, puc, insurance, ... */
    val type: String? = null,
    /** URL of the stored file. */
    val document: String? = null,
    @SerialName("identity_type_display") val identityTypeDisplay: String? = null,
    /** Backend IdentityStatusChoices: pending, verified, verification-failed, verification-expired. */
    val status: String? = null,
    @SerialName("is_verified") val isVerified: Boolean? = null,
    @SerialName("verified_on") val verifiedOn: String? = null,
    /** Free text or a JSON string; read leniently. */
    val details: JsonElement? = null,
)

interface DocumentApi {
    /**
     * Multipart form-data: `type` (text), `document` (file) and `customer` (text, the
     * customer UUID again — the Postman collection sends it, so we do too).
     * Returns 201 with the created record.
     */
    @Multipart
    @POST(DocumentPaths.IDENTIFICATIONS)
    suspend fun upload(
        @Path("customer_pk") customerId: String,
        @Part type: MultipartBody.Part,
        @Part document: MultipartBody.Part,
        @Part customer: MultipartBody.Part,
    ): Response<IdentificationDto>

    /** Raw body: may be a plain array or a paginated {"results": [...]} object. */
    @GET(DocumentPaths.IDENTIFICATIONS)
    suspend fun list(@Path("customer_pk") customerId: String): Response<ResponseBody>

    @GET(DocumentPaths.IDENTIFICATION_DETAIL)
    suspend fun detail(
        @Path("customer_pk") customerId: String,
        @Path("id") id: String,
    ): Response<IdentificationDto>
}
