package com.partload.driver.data.remote

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonObject

/**
 * Finds the CRM customer UUID in an auth/user-details JSON body.
 *
 * The backend nests it as `user.customer = {"id": ..., "full_name": ..., ...}`
 * (see `UserCustomerAdapterSerializer`) in login/signup responses, and as a
 * top-level `customer` object in the user-details response
 * (`GET /api/users/v1/auth/user/`). A plain string id under any of the known
 * keys is accepted too, so the lookup keeps working if the shape changes.
 * Returns null when the account has no linked customer (`customer` is `{}`).
 */
fun extractCustomerId(json: Json, text: String): String? = try {
    val root = json.parseToJsonElement(text).jsonObject
    val user = root["user"] as? JsonObject
    listOf(root, user).filterNotNull().firstNotNullOfOrNull { obj ->
        CUSTOMER_KEYS.firstNotNullOfOrNull { key ->
            when (val v = obj[key]) {
                is JsonPrimitive -> v.contentOrNull
                is JsonObject -> (v["id"] as? JsonPrimitive)?.contentOrNull
                else -> null
            }?.takeIf { it.isNotBlank() }
        }
    }
} catch (e: Exception) {
    null
}

private val CUSTOMER_KEYS = listOf("customer_id", "customer", "crm_customer_id", "crm_customer")
