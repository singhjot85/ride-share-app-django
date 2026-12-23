package com.partload.driver.data.documents

import com.partload.driver.domain.DriverDetails
import com.partload.driver.domain.VehicleInfo
import java.time.LocalDate

/**
 * Puts the data OCR extracted from the uploaded documents onto the Home / Info screens.
 * Only fields the documents really provide are replaced; everything else stays as it was.
 */
fun DriverDetails.withDocuments(records: Map<DocumentType, DocumentRecord>): DriverDetails {
    val license = records[DocumentType.DRIVING_LICENSE]?.takeIf { it.status == UploadStatus.COMPLETED }
        ?: return this
    val number = license.fields["license_number"]
    // A truck driver needs the commercial (transport) validity; fall back to non-transport.
    val expiry = parseDate(license.fields["valid_upto_transport"])
        ?: parseDate(license.fields["valid_upto_non_transport"])
    return copy(
        licenseNumber = number ?: licenseNumber,
        licenseExpiry = expiry ?: licenseExpiry,
    )
}

fun VehicleInfo.withDocuments(records: Map<DocumentType, DocumentRecord>): VehicleInfo {
    val rc = records.done(DocumentType.RC)
    val puc = records.done(DocumentType.POLLUTION)
    val insurance = records.done(DocumentType.INSURANCE)
    if (rc == null && puc == null && insurance == null) return this

    val number = rc?.fields?.get("registration_number")
        ?: insurance?.fields?.get("vehicle_number")
        ?: puc?.fields?.get("vehicle_number")
    val type = rc?.let { cleanVehicleType(it.fields) }
    return copy(
        number = number ?: this.number,
        type = type ?: this.type,
        rcExpiry = parseDate(rc?.fields?.get("registration_valid_upto")) ?: rcExpiry,
        pucExpiry = parseDate(puc?.fields?.get("valid_upto")) ?: pucExpiry,
        insuranceExpiry = parseDate(insurance?.fields?.get("valid_to")) ?: insuranceExpiry,
    )
}

private fun Map<DocumentType, DocumentRecord>.done(type: DocumentType): DocumentRecord? =
    this[type]?.takeIf { it.status == UploadStatus.COMPLETED }

/**
 * Builds vehicle info purely from completed OCR records (used when no
 * vehicle was saved on the device). Capacity stays 0 until a field for
 * it is extracted; expiries stay null when the OCR did not read them.
 */
fun vehicleInfoFromDocuments(records: Map<DocumentType, DocumentRecord>): VehicleInfo? {
    val rc = records.done(DocumentType.RC)
    val puc = records.done(DocumentType.POLLUTION)
    val insurance = records.done(DocumentType.INSURANCE)
    if (rc == null && puc == null && insurance == null) return null

    val number = rc?.fields?.get("registration_number")
        ?: insurance?.fields?.get("vehicle_number")
        ?: puc?.fields?.get("vehicle_number")
        ?: ""
    val type = rc?.let { cleanVehicleType(it.fields) } ?: ""
    return VehicleInfo(
        number = number,
        type = type,
        capacityKg = 0,
        rcExpiry = parseDate(rc?.fields?.get("registration_valid_upto")),
        pucExpiry = parseDate(puc?.fields?.get("valid_upto")),
        insuranceExpiry = parseDate(insurance?.fields?.get("valid_to")),
        fitnessExpiry = null,
        permitExpiry = null,
    )
}

/**
 * Builds driver details from the completed driving-license OCR record.
 * Only license-derived fields are real; rating/trips/experience stay 0
 * (hidden by the UI) until a backend profile endpoint provides them.
 */
fun driverDetailsFromDocuments(records: Map<DocumentType, DocumentRecord>): DriverDetails? {
    val license = records[DocumentType.DRIVING_LICENSE]?.takeIf { it.status == UploadStatus.COMPLETED }
        ?: return null
    val expiry = parseDate(license.fields["valid_upto_transport"])
        ?: parseDate(license.fields["valid_upto_non_transport"])
        ?: return null
    return DriverDetails(
        phone = license.fields["phone"] ?: "",
        licenseNumber = license.fields["license_number"] ?: "",
        licenseExpiry = expiry,
        experienceYears = 0,
        rating = 0f,
        totalTrips = 0,
        bloodGroup = license.fields["blood_group"] ?: "",
    )
}

private val RC_LABELS = listOf(
    "MODEL", "FUEL", "COLOUR", "COLOR", "MONTH/YEAR", "MONTH OF MFG", "CHASSIS", "ENGINE",
    "SEATING", "SPECIMEN", "REGISTRATION", "OWNER", "ADDRESS", "BODY TYPE", "UNLADEN",
    "GROSS VEHICLE", "WHEELBASE", "MANUFACTURE",
)

/**
 * The RC parser's maker/model values can swallow everything printed after
 * those labels on the certificate. Cut each at the next printed label so
 * the type reads like "MARUTI SUZUKI INDIA LTD SWIFT VDI", not a wall of text.
 */
private fun cleanVehicleType(fields: Map<String, String>): String? {
    val maker = cutAtRcLabels(fields["maker"].orEmpty())
    val model = cutAtRcLabels(fields["model"].orEmpty())
        .removePrefix(maker)
        .trim()
    val combined = listOf(maker, model).filter { it.isNotBlank() }.joinToString(" ")
        .ifBlank { cutAtRcLabels(fields["vehicle_class"].orEmpty()) }
    return combined.ifBlank { null }?.take(48)
}

private fun cutAtRcLabels(raw: String): String {
    val upper = raw.uppercase()
    var end = upper.length
    for (label in RC_LABELS) {
        val idx = upper.indexOf(" $label")
        if (idx > 0 && idx < end) end = idx
    }
    return upper.substring(0, end).trim().trim(':', '-', ' ').replace(Regex("\\s+"), " ")
}

/** API dates are ISO `YYYY-MM-DD`; anything else is ignored. */
private fun parseDate(value: String?): LocalDate? =
    value?.let { runCatching { LocalDate.parse(it) }.getOrNull() }
