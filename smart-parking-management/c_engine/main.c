#include "parking_engine.h"
#include <stdio.h>
#include <time.h>

static void print_stats(const char *label) {
    ParkingStats stats;
    if (get_parking_statistics(&stats) == ERR_OK) {
        printf("\n=== %s ===\n", label);
        printf("Total Slots      : %d\n", stats.total_slots);
        printf("Available Slots  : %d\n", stats.available_slots);
        printf("Occupied Slots   : %d\n", stats.occupied_slots);
        printf("Reserved Slots   : %d\n", stats.reserved_slots);
        printf("Maintenance Slots: %d\n", stats.maintenance_slots);
        printf("Occupancy        : %.1f%%\n", stats.occupancy_percentage);
        printf("Total Revenue    : INR %.2f\n", stats.total_revenue);
    }
}

int main(void) {
    printf("Smart Parking Management System - C Core Engine Self-Test\n");
    if (initialize_parking(36) != ERR_OK) {
        printf("Failed to initialize parking engine.\n");
        return 1;
    }

    int64_t now = (int64_t)time(NULL);
    int slot1 = 0, slot2 = 0, slot3 = 0;

    if (vehicle_entry("MH12AB1234", VEHICLE_CAR, "Aarav Sharma", CATEGORY_STANDARD, now - 7500, &slot1) == ERR_OK) {
        printf("[ENTRY] Car MH12AB1234 allocated to Slot #%d\n", slot1);
    }
    if (vehicle_entry("KA01EV9001", VEHICLE_EV, "Diya Patel", CATEGORY_EV_CHARGING, now - 3700, &slot2) == ERR_OK) {
        printf("[ENTRY] EV KA01EV9001 allocated to Slot #%d\n", slot2);
    }
    if (vehicle_entry("DL05BK4422", VEHICLE_BIKE, "Rohan Verma", CATEGORY_TWO_WHEELER, now - 1800, &slot3) == ERR_OK) {
        printf("[ENTRY] Bike DL05BK4422 allocated to Slot #%d\n", slot3);
    }

    if (vehicle_entry("MH12AB1234", VEHICLE_CAR, "Duplicate Test", CATEGORY_STANDARD, now, &slot1) == ERR_DUPLICATE_VEHICLE) {
        printf("[CHECK] Duplicate vehicle MH12AB1234 properly rejected.\n");
    }

    if (reserve_slot(15, "TN09VIP777") == ERR_OK) {
        printf("[RESERVE] Slot #15 reserved for TN09VIP777.\n");
    }

    print_stats("After Entries & Reservation");

    int exit_slot = 0, vtype = 0;
    int64_t entry_ts = 0;
    double duration = 0.0, fee = 0.0, base_fee = 0.0, extra_fee = 0.0;

    if (vehicle_exit("MH12AB1234", now, &exit_slot, &vtype, &entry_ts, &duration, &fee, &base_fee, &extra_fee) == ERR_OK) {
        printf("\n[EXIT] MH12AB1234 exited from Slot #%d | Duration: %.2f hrs | Base: INR %.2f | Extra: INR %.2f | Total Fee: INR %.2f\n",
               exit_slot, duration, base_fee, extra_fee, fee);
    }

    print_stats("After Exit");
    return 0;
}
