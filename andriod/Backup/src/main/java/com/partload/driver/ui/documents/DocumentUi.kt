package com.partload.driver.ui.documents

import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Badge
import androidx.compose.material.icons.filled.Description
import androidx.compose.material.icons.filled.Eco
import androidx.compose.material.icons.filled.Fingerprint
import androidx.compose.material.icons.filled.VerifiedUser
import androidx.compose.ui.graphics.vector.ImageVector
import com.partload.driver.data.documents.DocumentType

/** UI labels + icons for each document type (kept out of the data layer). */
val DocumentType.title: String
    get() = when (this) {
        DocumentType.AADHAAR -> "Aadhaar card"
        DocumentType.DRIVING_LICENSE -> "Driving license"
        DocumentType.INSURANCE -> "Vehicle insurance"
        DocumentType.POLLUTION -> "Pollution certificate (PUC)"
        DocumentType.RC -> "Registration certificate (RC)"
    }

val DocumentType.subtitle: String
    get() = when (this) {
        DocumentType.AADHAAR -> "Your Aadhaar card, clear and readable"
        DocumentType.DRIVING_LICENSE -> "Valid commercial license, clear and readable"
        DocumentType.INSURANCE -> "Current insurance policy document"
        DocumentType.POLLUTION -> "Valid pollution under control certificate"
        DocumentType.RC -> "Vehicle registration certificate"
    }

val DocumentType.icon: ImageVector
    get() = when (this) {
        DocumentType.AADHAAR -> Icons.Filled.Fingerprint
        DocumentType.DRIVING_LICENSE -> Icons.Filled.Badge
        DocumentType.INSURANCE -> Icons.Filled.VerifiedUser
        DocumentType.POLLUTION -> Icons.Filled.Eco
        DocumentType.RC -> Icons.Filled.Description
    }
