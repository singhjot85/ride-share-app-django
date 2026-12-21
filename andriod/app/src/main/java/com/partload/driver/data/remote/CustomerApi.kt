package com.partload.driver.data.remote

import okhttp3.ResponseBody
import retrofit2.Response
import retrofit2.http.GET
import retrofit2.http.Path

/**
 * Customers service (same /api/customers/v1/ prefix as the identifications API).
 *
 *   GET /customers/{id}/ -> { id, first_name, ..., status, phones[], identifications[], ... }
 *
 * Needs the Bearer token (the interceptor adds it to everything that is not a public auth call).
 */
object CustomerPaths {
    const val DETAIL = "/api/customers/v1/customers/{customer_pk}/"
}

interface CustomerApi {
    /** Raw body: we only need to know the customer exists and belongs to this session. */
    @GET(CustomerPaths.DETAIL)
    suspend fun detail(@Path("customer_pk") customerId: String): Response<ResponseBody>
}
