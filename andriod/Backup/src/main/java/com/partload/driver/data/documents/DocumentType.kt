package com.partload.driver.data.documents

/** Every document a new driver must upload before verification. */
enum class DocumentType(val apiValue: String) {
    AADHAAR("aadhaar"),
    DRIVING_LICENSE("driving_license"),
    INSURANCE("insurance"),
    POLLUTION("puc"),
    RC("registration_certificate");

    companion object {
        /** Step 1 of onboarding. */
        val driverDocuments = listOf(AADHAAR, DRIVING_LICENSE)

        /** Step 2 of onboarding. */
        val vehicleDocuments = listOf(INSURANCE, POLLUTION, RC)

        val all = driverDocuments + vehicleDocuments

        /** Maps the backend identification `type` string to a [DocumentType] (null if unknown to this app). */
        fun fromApi(value: String?): DocumentType? = values().firstOrNull { it.apiValue == value }
    }
}
