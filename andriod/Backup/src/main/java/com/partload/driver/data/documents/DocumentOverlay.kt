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
    val type = rc?.let {
        listOfNotNull(it.fields["maker"], it.fields["model"]).joinToString(" ").ifBlank { null }
            ?: it.fields["vehicle_class"]
    }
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

/** API dates are ISO `YYYY-MM-DD`; anything else is ignored. */
private fun parseDate(value: String?): LocalDate? =
    value?.let { runCatching { LocalDate.parse(it) }.getOrNull() }
