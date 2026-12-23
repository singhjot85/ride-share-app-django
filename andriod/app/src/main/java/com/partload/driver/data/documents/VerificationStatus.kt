package com.partload.driver.data.documents

enum class VerificationStatus {
    /** Driver has not uploaded documents yet. */
    NOT_SUBMITTED,

    /** Documents uploaded, verification team is reviewing (1-2 business days). */
    PENDING,

    VERIFIED,

    /** Reviewer rejected one or more documents; driver must re-upload. */
    REJECTED,
}
