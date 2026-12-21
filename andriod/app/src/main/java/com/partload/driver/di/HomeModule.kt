package com.partload.driver.di

import com.partload.driver.data.home.FakeHomeRepository
import com.partload.driver.data.home.HomeRepository
import com.partload.driver.data.repository.FakeProfileRepository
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
    // Swap these Fake* classes for real API-backed ones when the backend is ready.
    @Binds
    @Singleton
    abstract fun bindHomeRepository(impl: FakeHomeRepository): HomeRepository

    @Binds
    @Singleton
    abstract fun bindProfileRepository(impl: FakeProfileRepository): ProfileRepository

    @Binds
    @Singleton
    abstract fun bindTripRepository(impl: RemoteTripRepository): TripRepository
}
