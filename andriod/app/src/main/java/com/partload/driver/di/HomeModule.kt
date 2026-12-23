package com.partload.driver.di

import com.partload.driver.data.repository.LocalProfileRepository
import com.partload.driver.data.transit.RemoteTripRepository
import com.partload.driver.data.transit.TripRepository
import com.partload.driver.domain.ProfileRepository
import dagger.Binds
import dagger.Module
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent
import javax.inject.Singleton

@Module
@InstallIn(SingletonComponent::class)
abstract class HomeModule {
    @Binds
    @Singleton
    abstract fun bindProfileRepository(impl: LocalProfileRepository): ProfileRepository

    @Binds
    @Singleton
    abstract fun bindTripRepository(impl: RemoteTripRepository): TripRepository
}
